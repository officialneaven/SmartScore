"""Folder-first, portable storage for ScoreLocal sessions.

Each session is a self-contained folder named by its immutable ID. SQLite is
the fast local index; the project snapshot and hidden manifest travel with the
folder, so copying a session folder back into ``sessions/`` restores it.

    sessions/<session-id>/
      .scorelocal/session.json
      .scorelocal/files.json
      session.sqlite3
      project.json
      audio/vocal/<source audio>
      midi/<source and final .mid files>
      lyrics/source.md
      exports/...

The directory scanner follows the same folder-backed sync pattern as Denoise:
discover existing folders, reconcile their files, and rebuild the DB index if
the folder was copied without its database.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from refined_output import SCHEMA as REFINED_OUTPUT_SCHEMA, build_refined_output, prepare_project_for_storage


class SessionStoreError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class LocalSessionStore:
    DB_FILENAME = "session.sqlite3"
    PROJECT_FILENAME = "project.json"
    MANIFEST_DIR = ".scorelocal"
    MANIFEST_FILENAME = "session.json"
    FILES_FILENAME = "files.json"
    SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
    INVALID_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
    RESERVED_NAMES = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }

    def __init__(self, root: Path, legacy_roots: list[Path] | None = None):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.legacy_roots = [Path(path).resolve() for path in (legacy_roots or [])]
        self._syncing = False

    @staticmethod
    def _input_path(kind: str, filename: str) -> Path:
        if kind == "audio":
            return Path("audio/vocal") / filename
        if kind == "source_audio":
            return Path("audio/source") / filename
        if kind == "midi":
            path = Path(filename)
            return Path("midi") / (path.stem + ".mid")
        if kind == "lyrics":
            return Path("lyrics/source.md")
        return Path("inputs") / kind / filename

    @staticmethod
    def _atomic_json(path: Path, value: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        encoded = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
        try:
            if path.read_text(encoding="utf-8") == encoded:
                return
        except OSError:
            pass
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_text(encoded, encoding="utf-8")
        os.replace(temporary, path)

    @staticmethod
    def _atomic_text(path: Path, value: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if path.read_bytes() == value.encode("utf-8"):
                return
        except OSError:
            pass
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_bytes(value.encode("utf-8"))
        os.replace(temporary, path)

    @staticmethod
    def _file_record(path: Path, kind: str, original_name: str | None = None) -> dict[str, Any]:
        stat = path.stat()
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return {
            "kind": kind,
            "name": original_name or path.name,
            "path": path.as_posix(),
            "size": stat.st_size,
            "mtimeNs": stat.st_mtime_ns,
            "sha256": digest.hexdigest(),
        }

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _score_content_hash(project: dict[str, Any]) -> str:
        """Ignore rendering caches/revisions; any score or source edit invalidates final."""
        def clean(value):
            if isinstance(value, dict):
                return {k:clean(v) for k,v in value.items() if not k.startswith('_')}
            if isinstance(value, list):
                return [clean(item) for item in value]
            return value
        content = {key:project.get(key) for key in ('source','scoreAudioOffsetSamples','timelineShiftSamples','project',
                   'analysis','notes','lyricsText','lyricsDraft','lyricsDocument')}
        return hashlib.sha256(json.dumps(clean(content), sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()

    @classmethod
    def validate_session_id(cls, session_id: str) -> str:
        value = str(session_id or "").strip()
        if not cls.SESSION_ID_PATTERN.fullmatch(value):
            raise SessionStoreError("Invalid session ID", 400)
        return value

    @classmethod
    def validate_session_name(cls, name: str) -> str:
        value = str(name or "").strip()
        if not value:
            raise SessionStoreError("Session name cannot be empty", 422)
        if len(value) > 120:
            raise SessionStoreError("Session name must be 120 characters or fewer", 422)
        if value in {".", ".."} or value.endswith((".", " ")):
            raise SessionStoreError("Session name cannot end with a dot or space", 422)
        if cls.INVALID_NAME_CHARS.search(value):
            raise SessionStoreError("Session name contains a character that cannot be used in a folder name", 422)
        if value.split(".", 1)[0].upper() in cls.RESERVED_NAMES:
            raise SessionStoreError("Session name is reserved by Windows", 422)
        return value

    def _connect(self, db_path: Path) -> sqlite3.Connection:
        conn = sqlite3.connect(db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS session_info (
                session_id TEXT PRIMARY KEY,
                session_name TEXT NOT NULL,
                folder_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                project_title TEXT NOT NULL DEFAULT '',
                project_json TEXT
            );
            CREATE TABLE IF NOT EXISTS project_commands (
                command_id TEXT PRIMARY KEY,
                request_digest TEXT NOT NULL,
                revision INTEGER NOT NULL,
                result_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS project_migrations (
                command_id TEXT PRIMARY KEY,
                migration TEXT NOT NULL,
                base_revision INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                before_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS project_final_versions (
                revision INTEGER PRIMARY KEY,
                created_at TEXT NOT NULL,
                project_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS project_versions (
                revision INTEGER PRIMARY KEY,
                created_at TEXT NOT NULL,
                project_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS session_inputs (
                kind TEXT PRIMARY KEY CHECK(kind IN ('audio', 'midi', 'lyrics', 'source_audio', 'accompaniment', 'harmonic_instruments', 'chord_candidate')),
                original_name TEXT NOT NULL,
                relative_path TEXT NOT NULL,
                mime_type TEXT NOT NULL DEFAULT '',
                size_bytes INTEGER NOT NULL DEFAULT 0,
                sha256 TEXT NOT NULL DEFAULT '',
                file_mtime_ns INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_session_inputs_kind ON session_inputs(kind);
            """
        )
        schema = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='session_inputs'"
        ).fetchone()
        schema_sql = (schema[0] if schema else "") or ""
        required_kinds = ("source_audio", "accompaniment", "harmonic_instruments", "chord_candidate")
        if any(kind not in schema_sql for kind in required_kinds):
            # Migrate older per-session databases without dropping their inputs.
            conn.execute("DROP INDEX IF EXISTS idx_session_inputs_kind")
            conn.execute("ALTER TABLE session_inputs RENAME TO session_inputs_legacy")
            conn.execute(
                "CREATE TABLE session_inputs ("
                "kind TEXT PRIMARY KEY CHECK(kind IN ('audio', 'midi', 'lyrics', 'source_audio', 'accompaniment', 'harmonic_instruments', 'chord_candidate'))," 
                "original_name TEXT NOT NULL, relative_path TEXT NOT NULL, mime_type TEXT NOT NULL DEFAULT '', "
                "size_bytes INTEGER NOT NULL DEFAULT 0, sha256 TEXT NOT NULL DEFAULT '', "
                "file_mtime_ns INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT INTO session_inputs(kind, original_name, relative_path, mime_type, size_bytes, sha256, updated_at) "
                "SELECT kind, original_name, relative_path, mime_type, size_bytes, sha256, updated_at FROM session_inputs_legacy"
            )
            conn.execute("DROP TABLE session_inputs_legacy")
            conn.execute("CREATE INDEX idx_session_inputs_kind ON session_inputs(kind)")
        input_columns = {row[1] for row in conn.execute("PRAGMA table_info(session_inputs)")}
        if "file_mtime_ns" not in input_columns:
            conn.execute("ALTER TABLE session_inputs ADD COLUMN file_mtime_ns INTEGER NOT NULL DEFAULT 0")
        conn.commit()
        return conn

    def _session_paths(self) -> list[Path]:
        paths = []
        for folder in self.root.iterdir():
            if folder.is_dir() and not folder.is_symlink():
                db_path = folder / self.DB_FILENAME
                if db_path.is_file():
                    paths.append(db_path)
        return paths

    def _read_manifest(self, folder: Path) -> dict[str, Any] | None:
        candidates = (
            folder / self.MANIFEST_DIR / self.MANIFEST_FILENAME,
            folder / "manifest.json",
        )
        for path in candidates:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, json.JSONDecodeError):
                continue
        return None

    def _restore_database(self, folder: Path, manifest: dict[str, Any]) -> bool:
        """Rebuild the SQLite index from portable files when a session folder is copied back."""
        sid = folder.name
        try:
            self.validate_session_id(sid)
            if str(manifest.get("sessionId") or manifest.get("id") or "") != sid:
                return False
            name = self.validate_session_name(str(manifest.get("name") or sid))
            created = str(manifest.get("createdAt") or self._now())
            updated = str(manifest.get("updatedAt") or created)
            project = None
            project_path = folder / self.PROJECT_FILENAME
            if project_path.is_file():
                value = json.loads(project_path.read_text(encoding="utf-8"))
                if isinstance(value, dict):
                    project = value
            db_path = folder / self.DB_FILENAME
            with closing(self._connect(db_path)) as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO session_info(session_id, session_name, folder_name, created_at, updated_at, project_title, project_json) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (sid, name, sid, created, updated,
                     str((project or {}).get("project", {}).get("title") or manifest.get("projectTitle") or ""),
                     json.dumps(project, ensure_ascii=False, separators=(",", ":")) if project else None),
                )
                conn.commit()
            self._sync_external_assets(folder, force_hash=True)
            return True
        except (OSError, ValueError, TypeError, sqlite3.DatabaseError):
            return False

    def _sync_external_assets(self, folder: Path, force_hash: bool = False) -> None:
        """Reconcile input files with the DB index without copying or renaming user files."""
        db_path = folder / self.DB_FILENAME
        if not db_path.is_file():
            return
        manifest = self._read_manifest(folder) or {}
        manifest_inputs = manifest.get("inputs") if isinstance(manifest.get("inputs"), dict) else {}
        specs = {
            "audio": (folder / "audio" / "vocal", {".wav", ".mp3", ".flac", ".m4a", ".aiff", ".aif", ".ogg"}),
            "source_audio": (folder / "audio" / "source", {".wav", ".mp3", ".flac", ".m4a", ".aiff", ".aif", ".ogg"}),
            "midi": (folder / "midi", {".mid", ".midi"}),
            "lyrics": (folder / "lyrics", {".md"}),
        }
        project_changed = False
        with closing(self._connect(db_path)) as conn:
            for kind, (directory, extensions) in specs.items():
                pinned = manifest_inputs.get(kind) if isinstance(manifest_inputs, dict) else None
                pinned_path = pinned.get("path") if isinstance(pinned, dict) else None
                candidates = sorted(
                    (path for path in directory.glob("*") if path.is_file() and path.suffix.lower() in extensions),
                    key=lambda path: (path.name != Path(str(pinned_path or "")).name, path.name.casefold()),
                ) if directory.is_dir() else []
                selected = next((path for path in candidates if path.relative_to(folder).as_posix() == pinned_path), None) if pinned_path else None
                selected = selected or (candidates[0] if candidates else None)
                existing = conn.execute("SELECT * FROM session_inputs WHERE kind = ?", (kind,)).fetchone()
                if selected is None:
                    if existing and (folder / existing["relative_path"]).resolve().parent.is_relative_to(folder.resolve()):
                        conn.execute("DELETE FROM session_inputs WHERE kind = ?", (kind,))
                    continue
                stat = selected.stat()
                relative = selected.relative_to(folder).as_posix()
                original_name = "source lyrics" if kind == "lyrics" else selected.name
                unchanged = (existing and existing["relative_path"] == relative
                             and int(existing["size_bytes"]) == stat.st_size
                             and int(existing["file_mtime_ns"] or 0) == stat.st_mtime_ns)
                if unchanged and not force_hash:
                    continue
                if not unchanged and existing and existing["relative_path"] == relative and int(existing["size_bytes"]) == stat.st_size and int(existing["file_mtime_ns"] or 0) == stat.st_mtime_ns:
                    continue
                digest = hashlib.sha256()
                with selected.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                mime = "text/markdown; charset=utf-8" if kind == "lyrics" else (
                    "audio/midi" if kind == "midi" else "audio/wav" if selected.suffix.lower() == ".wav" else "application/octet-stream"
                )
                conn.execute(
                    "INSERT INTO session_inputs(kind, original_name, relative_path, mime_type, size_bytes, sha256, file_mtime_ns, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(kind) DO UPDATE SET "
                    "original_name=excluded.original_name, relative_path=excluded.relative_path, mime_type=excluded.mime_type, "
                    "size_bytes=excluded.size_bytes, sha256=excluded.sha256, file_mtime_ns=excluded.file_mtime_ns, updated_at=excluded.updated_at",
                    (kind, original_name, relative, mime, stat.st_size, digest.hexdigest(), stat.st_mtime_ns, self._now()),
                )
                if kind == "lyrics":
                    try:
                        lyrics_text = selected.read_text(encoding="utf-8")
                        project_row = conn.execute(
                            "SELECT project_json FROM session_info WHERE session_id = ?",
                            (folder.name,),
                        ).fetchone()
                        if project_row and project_row["project_json"]:
                            project = json.loads(project_row["project_json"])
                            project["lyricsText"] = lyrics_text
                            if isinstance(project.get("lyricsDocument"), dict):
                                project["lyricsDocument"]["rawSource"] = lyrics_text
                            conn.execute(
                                "UPDATE session_info SET project_json = ?, updated_at = ? WHERE session_id = ?",
                                (json.dumps(project, ensure_ascii=False, separators=(",", ":")), self._now(), folder.name),
                            )
                            project_changed = True
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                        pass
            conn.commit()
        if project_changed:
            self._write_project_snapshot(folder.name)

    def sync_from_folders(self) -> dict[str, int]:
        """Discover ID folders and refresh the local index; safe to call on every session-list load."""
        if self._syncing:
            return {"discovered": 0, "restored": 0, "updated": 0}
        self._syncing = True
        discovered = restored = updated = 0
        try:
            for folder in self.root.iterdir():
                if not folder.is_dir() or folder.is_symlink() or folder.name.startswith("."):
                    continue
                try:
                    self.validate_session_id(folder.name)
                except SessionStoreError:
                    continue
                db_path = folder / self.DB_FILENAME
                if not db_path.is_file():
                    manifest = self._read_manifest(folder)
                    if not manifest or not self._restore_database(folder, manifest):
                        continue
                    restored += 1
                    discovered += 1
                    continue
                discovered += 1
                try:
                    with closing(self._connect(db_path)) as conn:
                        row = conn.execute("SELECT session_id, updated_at FROM session_info LIMIT 1").fetchone()
                    if not row or row["session_id"] != folder.name:
                        manifest = self._read_manifest(folder)
                        if not manifest or not self._restore_database(folder, manifest):
                            continue
                    before = db_path.stat().st_mtime_ns
                    # Normalize legacy paths before scanning the canonical input
                    # directories. Scanning first would mistake legacy assets
                    # under inputs/ for deleted files and remove their index rows.
                    self._migrate_layout(folder)
                    self._sync_external_assets(folder)
                    after = db_path.stat().st_mtime_ns
                    if after != before:
                        updated += 1
                    self._write_portable_metadata(folder.name)
                except (OSError, sqlite3.DatabaseError, ValueError, json.JSONDecodeError):
                    continue
        finally:
            self._syncing = False
        return {"discovered": discovered, "restored": restored, "updated": updated}

    def _migrate_layout(self, folder: Path) -> None:
        """Move legacy input paths into the portable v2 layout and update the index."""
        db_path = folder / self.DB_FILENAME
        with closing(self._connect(db_path)) as conn:
            rows = conn.execute("SELECT * FROM session_inputs").fetchall()
            for row in rows:
                kind = row["kind"]
                if kind not in {"audio", "source_audio", "midi", "lyrics"}:
                    continue
                old_relative = Path(row["relative_path"])
                old_path = (folder / old_relative).resolve()
                if folder.resolve() not in old_path.parents or not old_path.is_file():
                    continue
                filename = "source.md" if kind == "lyrics" else self._safe_original_filename(row["original_name"])
                if kind == "midi":
                    filename = Path(filename).stem + ".mid"
                target_relative = self._input_path(kind, filename)
                target = folder / target_relative
                if old_path == target:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    old_digest = hashlib.sha256(old_path.read_bytes()).hexdigest()
                    target_digest = hashlib.sha256(target.read_bytes()).hexdigest()
                    if old_digest == target_digest:
                        old_path.unlink()
                    else:
                        target = target.with_name(f"{target.stem}-{uuid.uuid4().hex[:8]}{target.suffix}")
                        target_relative = target.relative_to(folder)
                        os.replace(old_path, target)
                else:
                    os.replace(old_path, target)
                stat = target.stat()
                digest = hashlib.sha256()
                with target.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                conn.execute(
                    "UPDATE session_inputs SET relative_path = ?, size_bytes = ?, sha256 = ?, file_mtime_ns = ?, updated_at = ? WHERE kind = ?",
                    (target_relative.as_posix(), stat.st_size, digest.hexdigest(), stat.st_mtime_ns, self._now(), kind),
                )
            conn.execute("UPDATE session_info SET folder_name = ? WHERE folder_name != ?", (folder.name, folder.name))
            conn.commit()
        legacy_inputs = folder / "inputs"
        if legacy_inputs.is_dir():
            for directory in sorted(legacy_inputs.rglob("*"), reverse=True):
                if directory.is_dir():
                    try:
                        directory.rmdir()
                    except OSError:
                        pass
            try:
                legacy_inputs.rmdir()
            except OSError:
                pass

    def _write_portable_metadata(self, session_id: str) -> None:
        try:
            db_path, _ = self._find_without_sync(session_id)
        except SessionStoreError:
            return
        folder = db_path.parent
        with closing(self._connect(db_path)) as conn:
            row = conn.execute("SELECT * FROM session_info WHERE session_id = ?", (session_id,)).fetchone()
            inputs = self._asset_rows(conn)
            project = json.loads(row["project_json"]) if row["project_json"] else None
        if project is not None and not (folder / self.PROJECT_FILENAME).is_file():
            self._atomic_json(folder / self.PROJECT_FILENAME, project)
        normalized_inputs = {
            kind: {
                "name": item["name"], "path": item["path"], "mimeType": item["mimeType"],
                "size": item["size"], "sha256": item["sha256"], "updatedAt": item["updatedAt"],
            }
            for kind, item in inputs.items()
        }
        manifest = {
            "schemaVersion": 1,
            "sessionId": row["session_id"],
            "name": row["session_name"],
            "folderName": session_id,
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
            "projectTitle": row["project_title"],
            "projectFile": self.PROJECT_FILENAME if project is not None else None,
            "inputs": normalized_inputs,
        }
        inventory = []
        for kind, item in inputs.items():
            inventory.append({"kind": kind, **item})
        for relative in ("midi", "exports"):
            directory = folder / relative
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*")):
                if not path.is_file() or any(item.get("path") == path.relative_to(folder).as_posix() for item in inventory):
                    continue
                stat = path.stat()
                inventory.append({
                    "kind": "output" if relative == "midi" and path.name == "final_kiam.mid" else "export",
                    "name": path.name,
                    "path": path.relative_to(folder).as_posix(),
                    "size": stat.st_size,
                    "mtimeNs": stat.st_mtime_ns,
                })
        meta = folder / self.MANIFEST_DIR
        self._atomic_json(meta / self.MANIFEST_FILENAME, manifest)
        self._atomic_json(meta / self.FILES_FILENAME, {"schemaVersion": 1, "files": inventory})

    def _write_project_snapshot(self, session_id: str) -> None:
        try:
            db_path, _ = self._find_without_sync(session_id)
        except SessionStoreError:
            return
        with closing(self._connect(db_path)) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute("SELECT project_json FROM session_info WHERE session_id = ?", (session_id,)).fetchone()
                if row and row["project_json"]:
                    self._atomic_text(db_path.parent / self.PROJECT_FILENAME, row["project_json"] + "\n")

    def _find_without_sync(self, session_id: str) -> tuple[Path, sqlite3.Row]:
        sid = self.validate_session_id(session_id)
        for db_path in self._session_paths():
            try:
                with closing(self._connect(db_path)) as conn:
                    row = conn.execute("SELECT * FROM session_info WHERE session_id = ?", (sid,)).fetchone()
                    if row:
                        return db_path, row
            except sqlite3.DatabaseError:
                continue
        raise SessionStoreError("Session not found", 404)

    def migrate_legacy_folders(self) -> dict[str, int]:
        """Migrate old name-based folders into ID folders, preserving their session IDs."""
        moved = skipped = 0
        for legacy_root in self.legacy_roots:
            if not legacy_root.is_dir() or legacy_root == self.root:
                continue
            for old_folder in legacy_root.iterdir():
                db_path = old_folder / self.DB_FILENAME
                if not old_folder.is_dir() or not db_path.is_file():
                    continue
                try:
                    with closing(self._connect(db_path)) as conn:
                        row = conn.execute("SELECT * FROM session_info LIMIT 1").fetchone()
                    if not row:
                        skipped += 1
                        continue
                    sid = self.validate_session_id(row["session_id"])
                    target = self.root / sid
                    if old_folder.resolve() == target.resolve():
                        self._migrate_layout(target)
                        self._write_portable_metadata(sid)
                        continue
                    if target.exists():
                        # Never overwrite a folder with a different session or unsynced user data.
                        existing_db = target / self.DB_FILENAME
                        with closing(self._connect(existing_db)) as conn:
                            existing = conn.execute("SELECT session_id FROM session_info LIMIT 1").fetchone()
                        if existing and existing["session_id"] == sid:
                            skipped += 1
                            continue
                        skipped += 1
                        continue
                    staging = self.root / f".migrate-{sid}-{uuid.uuid4().hex[:8]}"
                    shutil.copytree(old_folder, staging)
                    with closing(self._connect(staging / self.DB_FILENAME)) as conn:
                        copied = conn.execute("SELECT session_id FROM session_info LIMIT 1").fetchone()
                    if not copied or copied["session_id"] != sid:
                        shutil.rmtree(staging, ignore_errors=True)
                        skipped += 1
                        continue
                    os.replace(staging, target)
                    self._migrate_layout(target)
                    self._write_portable_metadata(sid)
                    shutil.rmtree(old_folder)
                    moved += 1
                except (OSError, sqlite3.DatabaseError, SessionStoreError):
                    skipped += 1
        return {"moved": moved, "skipped": skipped}

    def _find(self, session_id: str) -> tuple[Path, sqlite3.Row]:
        try:
            return self._find_without_sync(session_id)
        except SessionStoreError:
            if not self._syncing:
                self.sync_from_folders()
            return self._find_without_sync(session_id)

    @staticmethod
    def _asset_rows(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
        return {
            row["kind"]: {
                "kind": row["kind"],
                "name": row["original_name"],
                "path": row["relative_path"].replace("\\", "/"),
                "mimeType": row["mime_type"],
                "size": row["size_bytes"],
                "sha256": row["sha256"],
                "updatedAt": row["updated_at"],
            }
            for row in conn.execute("SELECT * FROM session_inputs ORDER BY kind")
        }

    def create(self, name: str | None = None, session_id: str | None = None) -> dict[str, Any]:
        sid = self.validate_session_id(session_id) if session_id else str(uuid.uuid4())
        session_name = self.validate_session_name(name or sid)
        folder = self.root / sid
        if folder.exists():
            # A same-name folder can only be reused if it is this session.
            for existing_db in self._session_paths():
                if existing_db.parent.resolve() == folder.resolve():
                    with closing(self._connect(existing_db)) as conn:
                        row = conn.execute("SELECT session_id FROM session_info").fetchone()
                        if row and row["session_id"] == sid:
                            return self.get(sid)
            raise SessionStoreError("A session folder with this name already exists", 409)

        folder.mkdir(parents=True, exist_ok=False)
        now = self._now()
        db_path = folder / self.DB_FILENAME
        try:
            with closing(self._connect(db_path)) as conn:
                conn.execute(
                    "INSERT INTO session_info(session_id, session_name, folder_name, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                    (sid, session_name, sid, now, now),
                )
                conn.commit()
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        for relative in ("audio/vocal", "audio/source", "midi", "lyrics", "exports", self.MANIFEST_DIR):
            (folder / relative).mkdir(parents=True, exist_ok=True)
        self._write_portable_metadata(sid)
        return self.get(sid)

    def list(self) -> list[dict[str, Any]]:
        self.sync_from_folders()
        sessions: list[dict[str, Any]] = []
        for db_path in self._session_paths():
            try:
                with closing(self._connect(db_path)) as conn:
                    row = conn.execute("SELECT * FROM session_info").fetchone()
                    if not row:
                        continue
                    inputs = self._asset_rows(conn)
                    project = json.loads(row["project_json"]) if row["project_json"] else None
                    validation = (((project or {}).get("refinedOutput") or {}).get("validation") or {})
                    sessions.append({
                        "id": row["session_id"],
                        "name": row["session_name"],
                        "folderName": row["folder_name"],
                        "createdAt": row["created_at"],
                        "updatedAt": row["updated_at"],
                        "projectTitle": row["project_title"],
                        "noteCount": len((project or {}).get("notes") or []),
                        "automaticDraft": bool((project or {}).get("autoTranscription")),
                        "finalized": bool(project and (project.get("finalization") or {}).get("contentHash") == self._score_content_hash(project)),
                        "validationStatus": validation.get("status") or "UNKNOWN",
                        "timingMismatchCount": validation.get("timingMismatchCount") or 0,
                        "sharedNoteWordCount": validation.get("sharedNoteWordCount") or 0,
                        "lyricsMissing": bool(validation.get("lyricsMissing")),
                        "notesMissing": bool(validation.get("notesMissing")),
                        "duration": ((project or {}).get("source") or {}).get("duration", 0),
                        "inputs": inputs,
                    })
            except (sqlite3.DatabaseError, json.JSONDecodeError):
                continue
        return sorted(sessions, key=lambda item: item["updatedAt"], reverse=True)

    def get(self, session_id: str) -> dict[str, Any]:
        db_path, row = self._find(session_id)
        snapshot_changed = False
        with closing(self._connect(db_path)) as conn:
            row = conn.execute("SELECT * FROM session_info WHERE session_id = ?", (session_id,)).fetchone()
            inputs = self._asset_rows(conn)
            project = json.loads(row["project_json"]) if row["project_json"] else None
            if project:
                canonical = prepare_project_for_storage(project, session_id)
                if canonical != project:
                    project = canonical
                    conn.execute(
                        "UPDATE session_info SET project_json = ? WHERE session_id = ?",
                        (json.dumps(project, ensure_ascii=False, separators=(",", ":")), session_id),
                    )
                    conn.commit()
                    snapshot_changed = True
        if snapshot_changed:
            self._write_project_snapshot(session_id)
        return {
            "id": row["session_id"],
            "name": row["session_name"],
            "folderName": row["folder_name"],
            "folderPath": str(db_path.parent),
            "databasePath": str(db_path),
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
            "projectTitle": row["project_title"],
            "project": project,
            "inputs": inputs,
        }

    def rename(self, session_id: str, new_name: str) -> dict[str, Any]:
        db_path, row = self._find(session_id)
        name = self.validate_session_name(new_name)
        with closing(self._connect(db_path)) as conn:
            conn.execute(
                "UPDATE session_info SET session_name = ?, folder_name = ?, updated_at = ? WHERE session_id = ?",
                (name, row["session_id"], self._now(), row["session_id"]),
            )
            conn.commit()
        self._write_portable_metadata(row["session_id"])
        return self.get(row["session_id"])

    @staticmethod
    def _safe_original_filename(filename: str) -> str:
        value = str(filename or "input").replace("\\", "/").split("/")[-1].strip()
        value = LocalSessionStore.INVALID_NAME_CHARS.sub("_", value).rstrip(". ")
        return value[:180] or "input"

    def save_input(self, session_id: str, kind: str, original_name: str,
                   data: bytes, mime_type: str = "") -> dict[str, Any]:
        if kind not in {"audio", "midi", "lyrics", "source_audio", "accompaniment", "harmonic_instruments", "chord_candidate"}:
            raise SessionStoreError("Unsupported session input type", 400)
        db_path, _ = self._find(session_id)
        folder = db_path.parent
        name = "source lyrics" if kind == "lyrics" else self._safe_original_filename(original_name)
        relative = self._input_path(kind, "source.md" if kind == "lyrics" else name)
        if kind == "midi":
            name = Path(name).stem + ".mid"
        destination = folder / relative
        now = self._now()
        record_name = "source lyrics" if kind == "lyrics" else name
        digest = hashlib.sha256(data).hexdigest()
        with closing(self._connect(db_path)) as conn:
            previous = conn.execute(
                "SELECT original_name, relative_path, mime_type, size_bytes, sha256, file_mtime_ns, updated_at "
                "FROM session_inputs WHERE kind = ?", (kind,)
            ).fetchone()
            if (previous and previous["sha256"] == digest
                    and previous["original_name"] == record_name
                    and previous["mime_type"] == mime_type and destination.is_file()):
                return {
                    "kind": kind,
                    "name": previous["original_name"],
                    "path": previous["relative_path"].replace("\\", "/"),
                    "mimeType": previous["mime_type"],
                    "size": previous["size_bytes"],
                    "sha256": previous["sha256"],
                    "updatedAt": previous["updated_at"],
                }
            destination.parent.mkdir(parents=True, exist_ok=True)
            temp = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
            temp.write_bytes(data)
            os.replace(temp, destination)
            if kind == "lyrics":
                info = conn.execute(
                    "SELECT project_json FROM session_info WHERE session_id = ?", (session_id,)
                ).fetchone()
                if info and info["project_json"]:
                    project = json.loads(info["project_json"])
                    project["lyricsText"] = data.decode("utf-8")
                    document = project.get("lyricsDocument")
                    if isinstance(document, dict):
                        document["rawSource"] = project["lyricsText"]
                    conn.execute(
                        "UPDATE session_info SET project_json = ? WHERE session_id = ?",
                        (json.dumps(project, ensure_ascii=False, separators=(",", ":")), session_id),
                    )
            conn.execute(
                "INSERT INTO session_inputs(kind, original_name, relative_path, mime_type, size_bytes, sha256, file_mtime_ns, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(kind) DO UPDATE SET "
                "original_name=excluded.original_name, relative_path=excluded.relative_path, "
                "mime_type=excluded.mime_type, size_bytes=excluded.size_bytes, sha256=excluded.sha256, file_mtime_ns=excluded.file_mtime_ns, updated_at=excluded.updated_at",
                (kind, record_name, relative.as_posix(), mime_type, len(data), digest, destination.stat().st_mtime_ns, now),
            )
            conn.execute("UPDATE session_info SET updated_at = ? WHERE session_id = ?", (now, session_id))
            conn.commit()
        if kind == "lyrics":
            self._write_project_snapshot(session_id)
        if previous and previous["relative_path"] != relative.as_posix():
            old_path = (folder / Path(previous["relative_path"])).resolve()
            if folder.resolve() in old_path.parents and old_path.is_file():
                old_path.unlink()
        self._write_portable_metadata(session_id)
        return {
            "kind": kind,
            "name": record_name,
            "path": relative.as_posix(),
            "mimeType": mime_type,
            "size": len(data),
            "sha256": digest,
            "updatedAt": now,
        }

    def get_input(self, session_id: str, kind: str) -> dict[str, Any]:
        if kind not in {"audio", "midi", "lyrics", "source_audio", "accompaniment", "harmonic_instruments", "chord_candidate"}:
            raise SessionStoreError("Unsupported session input type", 400)
        db_path, _ = self._find(session_id)
        with closing(self._connect(db_path)) as conn:
            row = conn.execute("SELECT * FROM session_inputs WHERE kind = ?", (kind,)).fetchone()
        if not row:
            raise SessionStoreError(f"Session has no {kind} input", 404)
        path = (db_path.parent / Path(row["relative_path"])).resolve()
        if db_path.parent.resolve() not in path.parents or not path.is_file():
            raise SessionStoreError("Session input file is missing", 404)
        return {"path": path, "name": row["original_name"], "mimeType": row["mime_type"]}

    def delete_input(self, session_id: str, kind: str) -> None:
        if kind not in {"audio", "midi", "lyrics", "source_audio", "accompaniment", "harmonic_instruments", "chord_candidate"}:
            raise SessionStoreError("Unsupported session input type", 400)
        db_path, _ = self._find(session_id)
        with closing(self._connect(db_path)) as conn:
            row = conn.execute("SELECT relative_path FROM session_inputs WHERE kind = ?", (kind,)).fetchone()
            conn.execute("DELETE FROM session_inputs WHERE kind = ?", (kind,))
            conn.execute("UPDATE session_info SET updated_at = ? WHERE session_id = ?", (self._now(), session_id))
            conn.commit()
        if row:
            path = (db_path.parent / Path(row["relative_path"])).resolve()
            if db_path.parent.resolve() in path.parents and path.is_file():
                path.unlink()
        self._write_portable_metadata(session_id)

    def apply_command(self, session_id: str, expected_revision: int,
                      command_id: str, command: dict[str, Any]) -> dict[str, Any]:
        """Commit a note edit and its retry result in one serialized transaction."""
        if not isinstance(command_id, str) or not 1 <= len(command_id) <= 128:
            raise SessionStoreError("commandId must be a nonempty string up to 128 characters", 422)
        if type(expected_revision) is not int or expected_revision < 0:
            raise SessionStoreError("expectedRevision must be a nonnegative integer", 422)
        if not isinstance(command, dict):
            raise SessionStoreError("command must be an object", 422)
        digest = hashlib.sha256(json.dumps(
            {"expectedRevision": expected_revision, "command": command},
            sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        db_path, _ = self._find(session_id)
        with closing(self._connect(db_path)) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                previous = conn.execute("SELECT * FROM project_commands WHERE command_id = ?",
                                        (command_id,)).fetchone()
                if previous:
                    if previous["request_digest"] != digest:
                        raise SessionStoreError("commandId was already used for another request", 409)
                    result = json.loads(previous["result_json"])
                else:
                    row = conn.execute("SELECT project_json FROM session_info WHERE session_id = ?",
                                       (session_id,)).fetchone()
                    if not row:
                        raise SessionStoreError("Session does not exist", 404)
                    project = json.loads(row["project_json"]) if row["project_json"] else {}
                    revision = int(project.get("revision") or 0)
                    if revision != expected_revision:
                        raise SessionStoreError("Project revision changed; reload before editing", 409)
                    from chord_arrangement import repair_legacy_blank_states
                    original = json.loads(json.dumps(project))
                    repaired = repair_legacy_blank_states(project)
                    if command.get('type') == 'apply_auto_transcription':
                        payload=command.get('payload') or {}
                        if project.get('notes') or project.get('autoTranscription'):
                            raise SessionStoreError('Phiên đã có bản nhạc; không ghi đè chỉnh sửa.',409)
                        expected=payload.get('expectedInputs')
                        actual={r['kind']:r['sha256'] for r in conn.execute("SELECT kind,sha256 FROM session_inputs WHERE kind IN ('audio','lyrics')")}
                        if not isinstance(expected,dict) or set(expected)!={'audio','lyrics'} or actual!=expected:
                            raise SessionStoreError('Audio hoặc lyrics đã thay đổi; hãy chạy lại.',409)
                        candidate=payload.get('project')
                        if not isinstance(candidate,dict) or (candidate.get('project') or {}).get('editorMode')!='words_draft':
                            raise SessionStoreError('Thiếu bản nháp words-first.',422)
                        if (candidate.get('source') or {}).get('sha256')!=actual['audio']:
                            raise SessionStoreError('Audio hash không khớp bản nháp.',409)
                        if hashlib.sha256(candidate.get('lyricsText','').encode('utf-8')).hexdigest()!=actual['lyrics']:
                            raise SessionStoreError('Lời bản nháp khác lời người dùng.',409)
                        project=self._validate_editor_snapshot(project,candidate)
                    elif command.get('type') == 'resolve_draft_word':
                        from automatic_score import resolve_word
                        try:resolve_word(project,command.get('payload'));project=self._validate_editor_snapshot(project,project)
                        except (ValueError,TypeError,KeyError) as error:raise SessionStoreError(str(error),422) from error
                    elif command.get('type') == 'resolve_vocal_extra':
                        from automatic_score import resolve_vocal_extra
                        try:resolve_vocal_extra(project,command.get('payload'));project=self._validate_editor_snapshot(project,project)
                        except (ValueError,TypeError,KeyError) as error:raise SessionStoreError(str(error),422) from error
                    elif command.get('type') == 'restore_project_version':
                        target = (command.get('payload') or {}).get('revision')
                        if type(target) is not int or target < 0:
                            raise SessionStoreError('Choose a saved revision to restore', 422)
                        saved = conn.execute('SELECT project_json FROM project_versions WHERE revision=?', (target,)).fetchone()
                        if not saved:
                            saved = conn.execute("SELECT json_extract(result_json, '$.project') FROM project_commands WHERE revision=?", (target,)).fetchone()
                        if not saved:
                            raise SessionStoreError('Saved version not found', 404)
                        project = self._validate_editor_snapshot(project, json.loads(saved[0]))
                    elif command.get("type") == "replace_project":
                        candidate = json.loads(json.dumps(command.get("payload")))
                        if isinstance(candidate, dict):
                            repaired += repair_legacy_blank_states(candidate, persisted=original)
                        project = self._validate_editor_snapshot(project, candidate)
                    elif command.get('type') == 'place_audio_timeline':
                        from timeline_placement import apply_placement
                        try:
                            apply_placement(project, command.get('payload'))
                            project = self._validate_editor_snapshot(project, project)
                        except (ValueError, TypeError, KeyError) as error:
                            raise SessionStoreError(str(error), 422) from error
                    elif command.get('type') == 'review_pitch_events':
                        from pitch_review import review_pitch_events
                        try:
                            review_pitch_events(project, command.get('payload'))
                            project = self._validate_editor_snapshot(project, project)
                        except (ValueError, TypeError, KeyError) as error:
                            raise SessionStoreError(str(error), 422) from error
                    elif command.get('type') == 'apply_reonset':
                        from reonset import apply_proposal
                        apply_proposal(project, command.get('payload'), db_path.parent, conn)
                        project = self._validate_editor_snapshot(project, project)
                    elif command.get('type') == 'edit_note_group':
                        from note_group_commands import apply_note_group
                        try:
                            apply_note_group(project, command.get('payload'))
                            project = self._validate_editor_snapshot(project, project)
                        except (ValueError, TypeError, KeyError) as error:
                            raise SessionStoreError(str(error), 422) from error
                    elif command.get("type") in {"move_note_flow", "trim_note_overlaps"}:
                        from melody_commands import apply_melody_command
                        try:
                            apply_melody_command(project, command)
                            project = self._validate_editor_snapshot(project, project)
                        except (ValueError, TypeError, KeyError) as error:
                            raise SessionStoreError(str(error), 422) from error
                    elif command.get("type") == "finalize_project":
                        if not isinstance(command.get('payload'), dict) or command['payload'].get('reviewed') is not True:
                            raise SessionStoreError('Confirm that you have reviewed the score before saving the final version', 422)
                        project = self._validate_editor_snapshot(project, project)
                        if (project.get('project') or {}).get('editorMode')=='words_draft' and any(
                                w.get('kind')!='PLACEHOLDER' and not w.get('attachedNoteIds') for w in project['lyricsDocument']['syllables']):
                            raise SessionStoreError('Còn từ chưa có mốc hoặc cao độ. Rà các từ chờ trước khi lưu bản cuối.',422)
                        notes = sorted(project['notes'], key=lambda note: note['startSample'])
                        if not notes:
                            raise SessionStoreError('Add notes before saving a final version', 422)
                        for first, second in zip(notes, notes[1:]):
                            if first['endSample'] > second['startSample']:
                                raise SessionStoreError(f"Notes {first['id']} and {second['id']} overlap; fix their timing before saving final", 422)
                        project['finalization'] = {'revision':revision+1, 'reviewedAt':self._now()}
                    elif command.get("type") in {"set_bar_tag", "delete_bar_tag"}:
                        self._apply_bar_tag(project, command)
                    elif command.get("type") in {"fill_chord_pattern", "insert_chord_slot", "update_chord_slot", "delete_chord_slot"}:
                        from chord_arrangement import apply_chord_command
                        try:
                            apply_chord_command(project, command)
                        except (ValueError, TypeError, KeyError) as error:
                            raise SessionStoreError(str(error), 422) from error
                    else:
                        self._apply_note_update(project, command)
                    if (original.get('project') or {}).get('editorMode') in ('strict','words_draft') and command.get('type') != 'restore_project_version':
                        if (project.get('project') or {}).get('editorMode') != original['project']['editorMode']:
                            raise SessionStoreError('Không thể bỏ chế độ 1 từ–1 nốt khi lưu. Dùng phục hồi phiên bản nếu cần quay lại.', 422)
                    if (project.get('project') or {}).get('editorMode') in ('strict','words_draft'):
                        # All command paths, including generic update_note, must pass.
                        self._validate_strict_words(project)
                    if repaired:
                        conn.execute("INSERT INTO project_migrations VALUES (?,?,?,?,?)",
                                     (command_id, 'chord-is-blank-v1', revision, self._now(),
                                      json.dumps(original, ensure_ascii=False)))
                    project["revision"] = revision + 1
                    project["updatedAt"] = self._now()
                    project = prepare_project_for_storage(project, session_id)
                    if command.get('type') == 'finalize_project':
                        project['finalization']['contentHash'] = self._score_content_hash(project)
                        conn.execute('INSERT INTO project_final_versions VALUES (?,?,?)',
                                     (project['revision'], project['updatedAt'], json.dumps(project, ensure_ascii=False)))
                    result = {"id": session_id, "commandId": command_id,
                              "revision": project["revision"], "project": project, "saved": True}
                    conn.execute('INSERT OR IGNORE INTO project_versions VALUES (?,?,?)',
                                 (revision, self._now(), json.dumps(original, ensure_ascii=False)))
                    conn.execute('INSERT OR REPLACE INTO project_versions VALUES (?,?,?)',
                                 (project['revision'], project['updatedAt'], json.dumps(project, ensure_ascii=False)))
                    conn.execute("UPDATE session_info SET project_json = ?, project_title = ?, updated_at = ? WHERE session_id = ?",
                                 (json.dumps(project, ensure_ascii=False), (project.get("project") or {}).get("title", ""), project["updatedAt"], session_id))
                    conn.execute("INSERT INTO project_commands VALUES (?,?,?,?)",
                                 (command_id, digest, project["revision"], json.dumps(result, ensure_ascii=False)))
            # Serialize mirror writes and read the latest committed revision.
            # A retry also repairs a mirror that failed after a successful commit.
            try:
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    current = conn.execute("SELECT project_json FROM session_info WHERE session_id = ?",
                                           (session_id,)).fetchone()
                    self._atomic_text(db_path.parent / self.PROJECT_FILENAME, current[0] + "\n")
                    snapshot = json.loads(current[0])
                    lyrics = snapshot.get("lyricsDraft", snapshot.get("lyricsText"))
                    if isinstance(lyrics, str):
                        relative = self._input_path("lyrics", "source.md")
                        destination = db_path.parent / relative
                        self._atomic_text(destination, lyrics)
                        data = lyrics.encode("utf-8")
                        conn.execute("INSERT INTO session_inputs(kind, original_name, relative_path, mime_type, size_bytes, sha256, file_mtime_ns, updated_at) "
                                     "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(kind) DO UPDATE SET "
                                     "relative_path=excluded.relative_path, mime_type=excluded.mime_type, size_bytes=excluded.size_bytes, "
                                     "sha256=excluded.sha256, file_mtime_ns=excluded.file_mtime_ns, updated_at=excluded.updated_at",
                                     ("lyrics", "source lyrics", relative.as_posix(), "text/markdown; charset=utf-8", len(data),
                                      hashlib.sha256(data).hexdigest(), destination.stat().st_mtime_ns, self._now()))
                self._write_portable_metadata(session_id)
            except OSError:
                result["mirrorPending"] = True
        return result

    @staticmethod
    def _validate_editor_snapshot(current: dict[str, Any], candidate: Any) -> dict[str, Any]:
        """Compatibility command for the existing editor; the server owns revision/projections."""
        if not isinstance(candidate, dict) or not isinstance(candidate.get("notes"), list):
            raise SessionStoreError("Project must contain a notes array", 422)
        source, old_source = candidate.get("source") or {}, current.get("source") or {}
        for key in ("sha256", "sampleRate", "duration"):
            old = old_source.get(key)
            if old and source.get(key) != old:
                raise SessionStoreError(f"Source audio {key} is immutable", 422)
        rate, duration = source.get("sampleRate", 0), source.get("duration", 0)
        if not all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in (rate, duration)):
            raise SessionStoreError("Project requires valid source audio timing", 422)
        shift = candidate.get('timelineShiftSamples', 0)
        if type(shift) is not int or not 0 <= shift <= rate*3600:
            raise SessionStoreError('Timeline placement must be an integer within 60 minutes', 422)
        ids = set()
        for note in candidate["notes"]:
            if not isinstance(note, dict) or not isinstance(note.get("id"), str) or not note["id"] or note["id"] in ids:
                raise SessionStoreError("Note IDs must be unique nonempty strings", 422)
            ids.add(note["id"])
            if any(type(note.get(k)) is not int for k in ("midi", "startSample", "endSample")):
                raise SessionStoreError("Note values must be integers", 422)
            if not 0 <= note["midi"] <= 127 or not 0 <= note["startSample"] < note["endSample"] <= round(rate * duration) + shift:
                raise SessionStoreError("Note must fit within source audio and MIDI range", 422)
        words = (candidate.get("lyricsDocument") or {}).get("syllables", [])
        word_ids = set()
        for word in words:
            if not isinstance(word, dict) or not isinstance(word.get("id"), str) or not word["id"] or word["id"] in word_ids:
                raise SessionStoreError("Word IDs must be unique nonempty strings", 422)
            word_ids.add(word["id"])
            links = word.get("attachedNoteIds", [])
            if not isinstance(links, list) or any(not isinstance(link, str) or link not in ids for link in links):
                raise SessionStoreError("Word refers to a missing note", 422)
        LocalSessionStore._validate_bar_tags(candidate)
        from chord_arrangement import validate_chord_slots
        try:
            validate_chord_slots(candidate)
        except (ValueError, TypeError) as error:
            raise SessionStoreError(str(error), 422) from error
        strict = (candidate.get("project") or {}).get("editorMode") in ('strict','words_draft')
        if strict:
            LocalSessionStore._validate_strict_words(candidate)
        result = json.loads(json.dumps(candidate))
        # Final status may only be granted by the reviewed finalize command.
        result.pop('finalization', None)
        if current.get('finalization'):
            result['finalization'] = json.loads(json.dumps(current['finalization']))
        return result

    @staticmethod
    def _validate_strict_words(candidate: dict[str, Any]) -> None:
        """Words-first strict contract: one spoken word maps to exactly one note, no overlap."""
        from refined_output import _lyrics_in_source_order
        notes = candidate.get("notes") or []
        all_words = (candidate.get('lyricsDocument') or {}).get('syllables') or []
        if any(not isinstance(w, dict) or not isinstance(w.get('id'), str) or not w['id'] for w in all_words):
            raise SessionStoreError('Strict words contract failed: invalid word ID', 422)
        if len({w['id'] for w in all_words}) != len(all_words):
            raise SessionStoreError('Strict words contract failed: duplicate word IDs', 422)
        words = [w for w in _lyrics_in_source_order(candidate) if w.get('kind') != 'PLACEHOLDER']
        draft=(candidate.get('project') or {}).get('editorMode')=='words_draft'
        if any(w.get('attachedNoteIds') for w in all_words if w.get('kind') == 'PLACEHOLDER'):
            raise SessionStoreError('Strict words contract failed: placeholder cannot own a note', 422)
        if len(notes)>len(words) or not draft and len(notes)!=len(words):
            raise SessionStoreError(
                f"Strict words contract failed: {len(words)} spoken words require {len(words)} notes, found {len(notes)}", 422)
        by_id = {}
        for note in notes:
            if (not isinstance(note, dict) or not isinstance(note.get('id'), str) or not note['id']
                    or note['id'] in by_id or any(type(note.get(k)) is not int for k in ('startSample', 'endSample', 'midi'))
                    or not 0 <= note['midi'] <= 127):
                raise SessionStoreError('Strict words contract failed: invalid or duplicate note', 422)
            by_id[note['id']] = note
        ordered = sorted(notes, key=lambda n: (n['startSample'], n['endSample']))
        previous = None
        for note in ordered:
            if note.get("endSample", 0) <= note.get("startSample", 0):
                raise SessionStoreError(f"Strict words contract failed: note {note.get('id')} has non-positive duration", 422)
            if previous is not None and note.get("startSample", 0) < previous.get("endSample", 0):
                raise SessionStoreError("Strict words contract failed: notes overlap in strict mode", 422)
            previous = note
        owners = set()
        previous_end = None
        for word in words:
            links = word.get("attachedNoteIds") or []
            if draft and not links:
                review=word.get('review') or {}
                if review.get('status')!='pending' or not review.get('reasons'):
                    raise SessionStoreError('Từ chưa có nốt phải có trạng thái chờ và lý do cần rà.',422)
                continue
            if not isinstance(links, list) or len(links) != 1 or not isinstance(links[0], str):
                raise SessionStoreError(
                    f"Strict words contract failed: word {word.get('id')} must attach exactly one note, got {len(links)}", 422)
            if links[0] not in by_id or links[0] in owners:
                raise SessionStoreError('Strict words contract failed: missing note or shared ownership', 422)
            owners.add(links[0]); note = by_id[links[0]]
            if previous_end is not None and note['startSample'] < previous_end:
                raise SessionStoreError('Strict words contract failed: note order differs from source lyrics', 422)
            previous_end = note['endSample']
            if (note.get('lyricSyllableId') not in (None, word['id'])
                    or note.get('lyricSyllableIds', [word['id']]) != [word['id']]):
                raise SessionStoreError('Strict words contract failed: inconsistent note-to-word link', 422)
        if len(owners)!=len(notes):raise SessionStoreError('Bản nháp có nốt không thuộc từ nào.',422)

    @staticmethod
    def _validate_bar_tags(project: dict[str, Any]) -> None:
        metadata = project.get("project") or {}
        if not isinstance(metadata, dict):
            raise SessionStoreError("Project metadata must be an object", 422)
        tags = metadata.get("barTags", [])
        if not isinstance(tags, list):
            raise SessionStoreError("Bar tags must be an array", 422)
        ids, indices = set(), set()
        for tag in tags:
            if not isinstance(tag, dict):
                raise SessionStoreError("Bar tag must be an object", 422)
            tag_id, index, label = tag.get("id"), tag.get("barIndex"), tag.get("label")
            if not isinstance(tag_id, str) or not 1 <= len(tag_id) <= 128 or tag_id in ids:
                raise SessionStoreError("Bar tag IDs must be unique nonempty strings", 422)
            if type(index) is not int or index < 0 or index in indices:
                raise SessionStoreError("Each bar can have one tag with a nonnegative bar index", 422)
            if not isinstance(label, str) or not 1 <= len(label.strip()) <= 80 or any(ord(c) < 32 for c in label):
                raise SessionStoreError("Bar tag name must be 1–80 characters without control characters", 422)
            if 'startSample' in tag and (type(tag['startSample']) is not int or tag['startSample'] < 0):
                raise SessionStoreError('Bar tag position must be a nonnegative sample', 422)
            ids.add(tag_id)
            indices.add(index)

    @staticmethod
    def _apply_bar_tag(project: dict[str, Any], command: dict[str, Any]) -> None:
        """Tags follow a musical bar, while notes/words keep their audio samples."""
        payload = command.get("payload")
        if not isinstance(payload, dict):
            raise SessionStoreError("Bar tag payload must be an object", 422)
        LocalSessionStore._validate_bar_tags(project)
        index = payload.get("barIndex")
        bars = build_refined_output(project)["timeline"]["bars"]
        if type(index) is not int or not 0 <= index < len(bars):
            raise SessionStoreError("Bar tag must refer to an existing bar", 422)
        metadata = project.setdefault("project", {})
        tags = metadata.get("barTags", [])
        if not isinstance(tags, list):
            raise SessionStoreError("Bar tags must be an array", 422)
        previous = next((tag for tag in tags if tag.get("barIndex") == index), None)
        if command["type"] == "delete_bar_tag":
            if previous is None:
                raise SessionStoreError("Bar tag does not exist", 404)
            metadata["barTags"] = [tag for tag in tags if tag["barIndex"] != index]
            return
        label = payload.get("label")
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 80 or any(ord(c) < 32 for c in label):
            raise SessionStoreError("Bar tag name must be 1–80 characters without control characters", 422)
        tag = {"id": previous["id"] if previous else str(uuid.uuid4()),
               "barIndex": index, "label": label.strip(),
               "startSample": previous.get('startSample', bars[index]['startSample']) if previous else bars[index]['startSample']}
        metadata["barTags"] = sorted([item for item in tags if item["barIndex"] != index] + [tag],
                                      key=lambda item: item["barIndex"])

    @staticmethod
    def _apply_note_update(project: dict[str, Any], command: dict[str, Any]) -> None:
        if command.get("type") != "update_note":
            raise SessionStoreError("Unsupported command type", 422)
        payload = command.get("payload")
        if not isinstance(payload, dict):
            raise SessionStoreError("payload must be an object", 422)
        changes = payload.get("changes")
        if not isinstance(changes, dict) or not changes or set(changes) - {"midi", "startSample", "endSample"}:
            raise SessionStoreError("changes must contain midi, startSample or endSample", 422)
        note = next((item for item in project.get("notes", []) if item.get("id") == payload.get("noteId")), None)
        if note is None:
            raise SessionStoreError("Note does not exist", 404)
        if any(type(value) is not int for value in changes.values()):
            raise SessionStoreError("Note values must be integers", 422)
        candidate = {**note, **changes}
        source = project.get("source") or {}
        rate, duration = source.get("sampleRate", 0), source.get("duration", 0)
        if not all(isinstance(value, (int, float)) and math.isfinite(value) and value > 0
                   for value in (rate, duration)):
            raise SessionStoreError("Project requires valid audio sample rate and duration", 422)
        if not 0 <= candidate.get("midi", -1) <= 127:
            raise SessionStoreError("MIDI pitch must be between 0 and 127", 422)
        if not 0 <= candidate.get("startSample", -1) < candidate.get("endSample", -1) <= round(rate * duration) + int(project.get('timelineShiftSamples') or 0):
            raise SessionStoreError("Note must fit within source audio", 422)
        note.update(changes)
        note["source"] = "USER_EDIT"

    def save_project(self, session_id: str, project: dict[str, Any],
                     expected_revision: int | None = None) -> dict[str, Any]:
        if expected_revision is not None and (type(expected_revision) is not int or expected_revision < 0):
            raise SessionStoreError("expectedRevision must be a nonnegative integer", 422)
        db_path, _ = self._find(session_id)
        now = self._now()
        project_copy = prepare_project_for_storage(project, session_id)
        encoded = json.dumps(project_copy, ensure_ascii=False, separators=(",", ":"))
        title = str((project_copy.get("project") or {}).get("title") or "")
        lyrics = project_copy.get("lyricsText")
        lyrics_digest = hashlib.sha256(lyrics.encode("utf-8")).hexdigest() if isinstance(lyrics, str) else None
        with closing(self._connect(db_path)) as conn:
            conn.execute("BEGIN IMMEDIATE")
            current_row = conn.execute('SELECT project_json FROM session_info WHERE session_id=?', (session_id,)).fetchone()
            current = json.loads(current_row[0]) if current_row[0] else {}
            strict_current = (current.get('project') or {}).get('editorMode') in ('strict','words_draft')
            if strict_current and (project_copy.get('project') or {}).get('editorMode') != current['project']['editorMode']:
                raise SessionStoreError('Use saved-version recovery to leave strict words mode', 422)
            if strict_current or (project_copy.get('project') or {}).get('editorMode') in ('strict','words_draft'):
                self._validate_editor_snapshot(current, project_copy)
            requires_base_revision = bool(conn.execute("SELECT 1 FROM project_commands LIMIT 1").fetchone())
            if requires_base_revision or expected_revision is not None:
                current_row = conn.execute("SELECT project_json FROM session_info WHERE session_id = ?",
                                           (session_id,)).fetchone()
                current = json.loads(current_row[0]) if current_row[0] else {}
                current_revision = int(current.get("revision") or 0)
                if project_copy != current and (expected_revision != current_revision
                                                or project_copy.get("revision") != current_revision + 1):
                    raise SessionStoreError("Project revision changed; reload before saving", 409)
            lyrics_changed = False
            if lyrics_digest is not None:
                asset = conn.execute(
                    "SELECT sha256, relative_path FROM session_inputs WHERE kind = 'lyrics'"
                ).fetchone()
                lyrics_changed = (not asset or asset["sha256"] != lyrics_digest
                                  or not (db_path.parent / asset["relative_path"]).is_file())
            conn.execute(
                "UPDATE session_info SET project_json = ?, project_title = ?, updated_at = ? WHERE session_id = ?",
                (encoded, title, now, session_id),
            )
            conn.execute('INSERT OR REPLACE INTO project_versions VALUES (?,?,?)',
                         (int(project_copy.get('revision') or 0), now, encoded))
            conn.commit()
        self._write_project_snapshot(session_id)
        if lyrics_changed and isinstance(lyrics, str):
            self.save_input(session_id, "lyrics", "source lyrics", lyrics.encode("utf-8"), "text/markdown; charset=utf-8")
        else:
            self._write_portable_metadata(session_id)
        return {
            "id": session_id,
            "projectTitle": title,
            "updatedAt": now,
            "revision": project_copy.get("revision"),
            "refinedRevision": (project_copy.get("refinedOutput") or {}).get("revision"),
            "project": project_copy,
            "canonicalSchema": REFINED_OUTPUT_SCHEMA,
            "saved": True,
        }

    def save_output_file(self, session_id: str, relative_path: str, data: bytes) -> dict[str, Any]:
        db_path, _ = self._find(session_id)
        folder = db_path.parent.resolve()
        relative = Path(str(relative_path).replace("\\", "/"))
        if relative.is_absolute() or ".." in relative.parts or relative.parts[0] not in {"midi", "exports"}:
            raise SessionStoreError("Output path must stay inside the session midi or exports folder", 400)
        destination = (folder / relative).resolve()
        if folder not in destination.parents:
            raise SessionStoreError("Output path is outside the session folder", 400)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_bytes(data)
        os.replace(temporary, destination)
        with closing(self._connect(db_path)) as conn:
            conn.execute("UPDATE session_info SET updated_at = ? WHERE session_id = ?", (self._now(), session_id))
            conn.commit()
        self._write_portable_metadata(session_id)
        return {"path": relative.as_posix(), "size": len(data), "saved": True}

    def delete(self, session_id: str) -> None:
        db_path, _ = self._find(session_id)
        folder = db_path.parent.resolve()
        if folder.parent != self.root or folder == self.root:
            raise SessionStoreError("Refusing to delete a path outside the session root", 400)
        shutil.rmtree(folder)


_repo_root = Path(__file__).resolve().parent
_legacy_data_root = Path(os.environ.get("SCORE_ENGINE_DATA_DIR", _repo_root / "local_data"))
_session_root = Path(os.environ.get("SCORE_ENGINE_SESSION_DIR", _repo_root / "sessions"))
session_store = LocalSessionStore(
    _session_root,
    legacy_roots=[_legacy_data_root / "sessions"],
)
