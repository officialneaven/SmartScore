"""Portable JSON with bounded binary chunks; imports publish only after validation.

No SQLite file or SQL supplied by an import is executed. Only known table columns
are reconstructed. Staging and trash are siblings of the discoverable session root.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path, PurePosixPath

import ijson

from session_store import LocalSessionStore, SessionStoreError

SCHEMA = 'kiam.session/v1'
CHUNK = 384 * 1024
MAX_BYTES = 2 * 1024**3
MAX_METADATA = 32 * 1024**2
TABLES = ('session_info', 'session_inputs', 'project_commands', 'project_migrations',
          'project_final_versions', 'project_versions')
ASSET_ROOTS = {'audio', 'midi', 'lyrics', 'inputs', 'exports', 'references', 'annotations', 'history'}
HISTORY_TABLES = TABLES[2:]


def _error(message, status=422):
    raise SessionStoreError(message, status)


def _path(value):
    if not isinstance(value, str) or '\\' in value:
        _error('Invalid asset path')
    path = PurePosixPath(value)
    if path.is_absolute() or len(path.parts) < 2 or path.parts[0] not in ASSET_ROOTS:
        _error('Asset path is outside supported session folders')
    for part in path.parts:
        if part in {'.', '..'} or part.endswith(('.', ' ')) or LocalSessionStore.INVALID_NAME_CHARS.search(part):
            _error('Invalid asset filename')
        if part.split('.')[0].upper() in LocalSessionStore.RESERVED_NAMES:
            _error('Reserved asset filename')
    if path.as_posix() != value:
        _error('Noncanonical asset path')
    return Path(*path.parts)


def _hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def work_root(store):
    root = store.root.parent / (store.root.name + '-portable')
    root.mkdir(exist_ok=True)
    return root


def export_session(store, session_id):
    """Materialize a stable download on disk, without base64-ing entire audio in RAM."""
    detail = store.get(session_id)
    folder = Path(detail['folderPath']).resolve()
    output = work_root(store) / (str(uuid.uuid4()) + '.json')
    history_root = work_root(store) / ('export-' + str(uuid.uuid4()))
    history_root.mkdir()
    try:
        with closing(store._connect(folder / store.DB_FILENAME)) as conn:
            conn.execute('BEGIN IMMEDIATE')
            tables = {table: [dict(row) for row in conn.execute(f'SELECT * FROM {table}')] if table not in HISTORY_TABLES else [] for table in TABLES}
            assets = []
            paths = {}
            for table in HISTORY_TABLES:
                path = history_root / (table + '.jsonl.gz')
                with gzip.open(path, 'wt', encoding='utf-8') as stream:
                    for row in conn.execute(f'SELECT * FROM {table}'):
                        stream.write(json.dumps(dict(row), ensure_ascii=False, allow_nan=False) + '\n')
                relative = 'history/' + path.name
                paths[relative] = path
                assets.append({'path': relative, 'size': path.stat().st_size, 'sha256': _hash(path)})
            for path in sorted(folder.rglob('*')):
                if path.is_symlink():
                    _error('Cannot export symlink assets')
                if not path.is_file() or path.relative_to(folder).parts[0] not in ASSET_ROOTS - {'history'}:
                    continue
                relative = path.relative_to(folder).as_posix()
                _path(relative)
                paths[relative] = path
                assets.append({'path': relative, 'size': path.stat().st_size, 'sha256': _hash(path)})
            if sum(a['size'] for a in assets) > MAX_BYTES or len(assets) > 10000:
                _error('Session exceeds the 2 GiB / 10000 asset export limit', 413)
            by_path = {a['path']: a for a in assets}
            for item in tables['session_inputs']:
                asset = by_path.get(item['relative_path'])
                if not asset or asset['sha256'] != item['sha256']:
                    _error('Session assets changed or are missing; save and retry export', 409)
            manifest = {'schema': SCHEMA, 'exportedAt': store._now(), 'originalSessionId': session_id,
                        'tables': tables, 'assets': assets}
            metadata = json.dumps(manifest, ensure_ascii=False, allow_nan=False)
            if len(metadata.encode()) > MAX_METADATA:
                _error('Session history exceeds the 32 MiB metadata limit', 413)
            with output.open('w', encoding='utf-8', newline='\n') as stream:
                stream.write('{"manifest":' + metadata + ',"chunks":[')
                first = True
                for asset in assets:
                    digest = hashlib.sha256()
                    with paths[asset['path']].open('rb') as source:
                        index = 0
                        for data in iter(lambda: source.read(CHUNK), b''):
                            digest.update(data)
                            if not first:
                                stream.write(',')
                            stream.write(json.dumps({'path': asset['path'], 'index': index,
                                                     'data': base64.b64encode(data).decode('ascii')}))
                            first = False
                            index += 1
                    if digest.hexdigest() != asset['sha256']:
                        _error('Audio changed during export; retry', 409)
                stream.write(']}')
            conn.rollback()
        return output
    except Exception:
        output.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(history_root, ignore_errors=True)


def _remap_project(value, old_id, new_id):
    if not isinstance(value, dict):
        _error('Invalid project snapshot')
    for key in ('id', 'sessionId'):
        if value.get(key) == old_id:
            value[key] = new_id
    return value


def import_session(store, source, *, name=None):
    """Always imports as a new ID. On any failure no active session is created."""
    source = Path(source)
    if source.stat().st_size > MAX_BYTES * 1.4 + MAX_METADATA:
        _error('JSON exceeds the portable session size limit', 413)
    staging = work_root(store) / ('import-' + str(uuid.uuid4()))
    staging.mkdir()
    try:
        # Read only the leading manifest; chunk data is streamed in a second pass.
        with source.open('rb') as stream:
            limited = stream.read(MAX_METADATA + 1024)
        try:
            manifest = next(ijson.items(limited, 'manifest', use_float=True))
        except (StopIteration, ValueError, ijson.JSONError) as exc:
            raise SessionStoreError('Missing, invalid or oversized session manifest', 422) from exc
        if manifest.get('schema') != SCHEMA:
            _error('Unsupported portable session version')
        tables = manifest.get('tables')
        assets = manifest.get('assets')
        if not isinstance(tables, dict) or set(tables) != set(TABLES) or not isinstance(assets, list) or len(assets) > 10000:
            _error('Incomplete session manifest')
        sid = str(uuid.uuid4())
        old_id = store.validate_session_id(manifest.get('originalSessionId'))
        info = tables['session_info']
        if len(info) != 1 or info[0].get('session_id') != old_id:
            _error('Session identity does not match manifest')
        session_name = store.validate_session_name(name if name is not None else info[0]['session_name'])
        expected, seen_case, total = {}, set(), 0
        for asset in assets:
            relative = _path(asset.get('path')).as_posix()
            if relative.casefold() in seen_case or type(asset.get('size')) is not int or not 0 <= asset['size'] <= MAX_BYTES:
                _error('Duplicate asset path or invalid size')
            seen_case.add(relative.casefold())
            total += asset['size']
            expected[relative] = {**asset, 'received': 0, 'chunks': 0, 'digest': hashlib.sha256()}
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
        if total > MAX_BYTES:
            _error('Decoded assets exceed 2 GiB', 413)
        with source.open('rb') as stream:
            for chunk in ijson.items(stream, 'chunks.item', use_float=True):
                item = expected.get(chunk.get('path'))
                if item is None or chunk.get('index') != item['chunks'] or not isinstance(chunk.get('data'), str) or len(chunk['data']) > CHUNK * 4 // 3:
                    _error('Unknown, out-of-order or oversized asset chunk')
                data = base64.b64decode(chunk['data'], validate=True)
                if not data or item['received'] + len(data) > item['size']:
                    _error('Asset size mismatch')
                with (staging / item['path']).open('ab') as destination:
                    destination.write(data)
                item['received'] += len(data)
                item['chunks'] += 1
                item['digest'].update(data)
        for item in expected.values():
            if item['received'] != item['size'] or item['digest'].hexdigest() != item['sha256']:
                _error('Asset checksum or byte count mismatch')
        for item in tables['session_inputs']:
            asset = expected.get(item['relative_path'])
            if not asset or asset['sha256'] != item['sha256'] or asset['size'] != item['size_bytes']:
                _error('Input record does not match its asset')
            item['file_mtime_ns'] = (staging / asset['path']).stat().st_mtime_ns
        info[0].update(session_id=sid, session_name=session_name, folder_name=sid)
        decoded_history = 0
        with closing(store._connect(staging / store.DB_FILENAME)) as conn:
            for table in TABLES:
                columns = [row[1] for row in conn.execute(f'PRAGMA table_info({table})')]
                def rows():
                    nonlocal decoded_history
                    yield from tables[table]
                    history_path = staging / 'history' / (table + '.jsonl.gz')
                    if table in HISTORY_TABLES and history_path.is_file():
                        with gzip.open(history_path, 'rt', encoding='utf-8') as stream:
                            while line := stream.readline(MAX_METADATA + 1):
                                decoded_history += len(line.encode('utf-8'))
                                if len(line) > MAX_METADATA or decoded_history > MAX_BYTES:
                                    _error('Decoded history exceeds supported size', 413)
                                yield json.loads(line)
                for row in rows():
                    if not isinstance(row, dict) or set(row) != set(columns):
                        _error('Unsupported session table columns')
                    for column in ('project_json', 'before_json', 'result_json'):
                        if row.get(column):
                            value = json.loads(row[column])
                            if column == 'result_json':
                                if value.get('id') == old_id:
                                    value['id'] = sid
                                project = value.get('project')
                            else:
                                project = value
                            if project:
                                _remap_project(project, old_id, sid)
                                # Historical drafts may contain old conflicts. Preserve them as data;
                                # restoring a version still passes current command validation.
                                if table in {'session_info', 'project_final_versions'}:
                                    store._validate_editor_snapshot({}, project)
                            row[column] = json.dumps(value, ensure_ascii=False, allow_nan=False)
                    conn.execute(f'INSERT INTO {table} ({",".join(columns)}) VALUES ({",".join("?" for _ in columns)})',
                                 [row[key] for key in columns])
            conn.commit()
        history_folder = staging / 'history'
        if history_folder.is_dir():
            shutil.rmtree(history_folder)
        # Generate portable mirrors in isolated store before atomically publishing.
        isolated_root = staging.parent / ('publish-' + sid)
        isolated_root.mkdir()
        try:
            os.replace(staging, isolated_root / sid)
            isolated = LocalSessionStore(isolated_root)
            isolated._write_project_snapshot(sid)
            isolated._write_portable_metadata(sid)
            os.rename(isolated_root / sid, store.root / sid)
        finally:
            shutil.rmtree(isolated_root, ignore_errors=True)
        return store.get(sid)
    except SessionStoreError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, sqlite3.Error, gzip.BadGzipFile, EOFError, ijson.JSONError) as exc:
        raise SessionStoreError('Invalid portable session JSON: ' + str(exc), 422) from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def duplicate_session(store, session_id):
    detail = store.get(session_id)
    snapshot = export_session(store, session_id)
    try:
        return import_session(store, snapshot, name=detail['name'][:109] + ' (bản sao)')
    finally:
        snapshot.unlink(missing_ok=True)


def trash_root(store):
    root = store.root.parent / (store.root.name + '-trash')
    root.mkdir(exist_ok=True)
    return root


def trash_session(store, session_id):
    detail = store.get(session_id)
    source = Path(detail['folderPath']).resolve()
    if source.parent != store.root or source.is_symlink():
        _error('Invalid session folder')
    token = str(uuid.uuid4())
    bucket = trash_root(store) / token
    bucket.mkdir()
    store._atomic_json(bucket / 'receipt.json', {'id': session_id, 'name': detail['name'],
                                              'deletedAt': store._now(), 'trashId': token})
    try:
        os.rename(source, bucket / session_id)
    except OSError as exc:
        shutil.rmtree(bucket)
        raise SessionStoreError('Phiên đang được sử dụng; đóng thao tác đang chạy rồi thử xóa lại.', 409) from exc
    return {'deleted': True, 'id': session_id, 'trashId': token, 'recoverable': True}


def list_trash(store):
    return [json.loads(p.read_text(encoding='utf-8')) for p in trash_root(store).glob('*/receipt.json')
            if (p.parent / json.loads(p.read_text(encoding='utf-8'))['id']).is_dir()]


def restore_session(store, token):
    try:
        valid = str(uuid.UUID(token)) == token
    except ValueError:
        valid = False
    if not valid:
        _error('Invalid trash ID')
    bucket = trash_root(store) / token
    receipt = bucket / 'receipt.json'
    if not receipt.is_file():
        _error('Deleted session not found', 404)
    record = json.loads(receipt.read_text(encoding='utf-8'))
    sid = store.validate_session_id(record['id'])
    if (store.root / sid).exists():
        _error('Session ID already exists; restore would overwrite it', 409)
    os.rename(bucket / sid, store.root / sid)
    receipt.unlink()
    bucket.rmdir()
    return store.get(sid)


def versions(store, session_id):
    path, _ = store._find(session_id)
    with closing(store._connect(path)) as conn:
        # Older sessions already retain accepted command results. Expose those
        # revisions without duplicating hundreds of MB into a migration table.
        result = {row['revision']: {'revision': row['revision'], 'createdAt': row['created_at'],
                                   'noteCount': row['note_count'], 'final': bool(row['is_final'])}
                  for row in conn.execute("SELECT revision, json_extract(result_json, '$.project.updatedAt') AS created_at, "
                                          "json_array_length(result_json, '$.project.notes') AS note_count, "
                                          "json_type(result_json, '$.project.finalization') IS NOT NULL AS is_final "
                                          "FROM project_commands WHERE json_type(result_json, '$.project.notes')='array'")}
        for row in conn.execute('SELECT * FROM project_versions ORDER BY revision DESC'):
            project = json.loads(row['project_json'])
            if isinstance(project.get('notes'), list) and project.get('source'):
                result[row['revision']] = {'revision': row['revision'], 'createdAt': row['created_at'],
                                          'noteCount': len(project['notes']), 'final': bool(project.get('finalization'))}
        return sorted(result.values(), key=lambda item:item['revision'], reverse=True)


def restore_version(store, session_id, revision, expected_revision, command_id):
    path, _ = store._find(session_id)
    with closing(store._connect(path)) as conn:
        row = conn.execute('SELECT project_json FROM project_versions WHERE revision=?', (revision,)).fetchone()
        if not row:
            row = conn.execute("SELECT json_extract(result_json, '$.project') FROM project_commands WHERE revision=?", (revision,)).fetchone()
    if not row:
        _error('Saved version not found', 404)
    return store.apply_command(session_id, expected_revision, command_id,
                               {'type': 'restore_project_version', 'payload': {'revision': revision}})
