"""Read-only, deterministic session audit. Never reconciles or rewrites the store."""
from contextlib import closing
import argparse
import hashlib
import json
import sqlite3
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from session_store import LocalSessionStore
from refined_output import build_refined_output


def read_database_project(db_path, session_id):
    """Read a stable copy, including WAL, without creating sidecars in the session."""
    files = [db_path, db_path.with_name(db_path.name + '-wal')]

    def signature():
        return [(path.stat().st_size, path.stat().st_mtime_ns) if path.exists() else None
                for path in files]

    for _ in range(3):
        before = signature()
        with tempfile.TemporaryDirectory() as temporary:
            snapshot = Path(temporary) / db_path.name
            for path in files:
                if path.exists():
                    shutil.copy2(path, Path(temporary) / path.name)
            if before != signature():
                continue
            with closing(sqlite3.connect(snapshot.as_uri() + '?mode=ro', uri=True)) as connection:
                row = connection.execute('SELECT project_json FROM session_info WHERE session_id = ?',
                                         (session_id,)).fetchone()
                return json.loads(row[0]) if row and row[0] else None
    raise OSError('Database kept changing while capturing audit snapshot')


def audit_session(session_dir):
    folder = Path(session_dir).resolve()
    issues = []

    def issue(code, field, **details):
        issues.append({'code': code, 'field': field, **details})

    def read_json(relative):
        try:
            return json.loads((folder / relative).read_text(encoding='utf-8'))
        except (OSError, ValueError) as error:
            issue('unreadable_json', str(relative), message=str(error))
            return {}

    manifest = read_json(Path(LocalSessionStore.MANIFEST_DIR) / LocalSessionStore.MANIFEST_FILENAME)
    project = read_json(LocalSessionStore.PROJECT_FILENAME)
    db_path = folder / LocalSessionStore.DB_FILENAME
    db_project = None
    try:
        db_project = read_database_project(db_path, manifest.get('sessionId', folder.name))
    except (OSError, sqlite3.Error, ValueError) as error:
        issue('unreadable_database', LocalSessionStore.DB_FILENAME, message=str(error))
    if db_project != project:
        issue('snapshot_mismatch', 'project.json', jsonRevision=project.get('revision'),
              databaseRevision=(db_project or {}).get('revision'))

    audio = {}
    audio_ref = manifest.get('inputs', {}).get('audio', {})
    relative = audio_ref.get('path')
    if relative:
        source_path = (folder / relative).resolve()
        if not source_path.is_relative_to(folder):
            issue('path_outside_session', 'inputs.audio.path')
        else:
            try:
                with source_path.open('rb') as stream:
                    audio['sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
                if source_path.suffix.lower() == '.wav':
                    with wave.open(str(source_path), 'rb') as stream:
                        audio.update(sampleRateHz=stream.getframerate(), channels=stream.getnchannels(),
                                     frameCount=stream.getnframes(), durationSeconds=stream.getnframes()/stream.getframerate())
                else:
                    probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0',
                                            '-show_entries', 'stream=sample_rate,channels,duration:format=duration',
                                            '-of', 'json', str(source_path)], capture_output=True,
                                           text=True, check=True, timeout=30)
                    metadata = json.loads(probe.stdout)
                    stream = metadata['streams'][0]
                    audio.update(sampleRateHz=int(stream['sample_rate']), channels=stream['channels'],
                                 durationSeconds=float(stream.get('duration') or metadata['format']['duration']),
                                 durationMethod='ffprobe', frameCount=None)
                if audio_ref.get('sha256') and audio_ref['sha256'] != audio['sha256']:
                    issue('audio_hash_mismatch', 'inputs.audio.sha256')
            except (OSError, ValueError, KeyError, IndexError, wave.Error, subprocess.SubprocessError) as error:
                issue('audio_probe_failed', 'inputs.audio.path', message=str(error))
    else:
        issue('audio_missing', 'inputs.audio')

    source = project.get('source', {})
    rate = source.get('sampleRate', 0)
    duration = audio.get('durationSeconds', source.get('duration', 0))
    limit = round(duration * rate)
    if audio.get('durationSeconds') and abs(source.get('duration', 0) - duration) > 0.05:
        issue('audio_duration_mismatch', 'source.duration', stored=source.get('duration'), probed=duration)
    notes = project.get('notes', [])
    words = project.get('lyricsDocument', {}).get('syllables', [])
    if not notes:
        issue('score_has_no_notes', 'notes')
    note_ids = {note.get('id') for note in notes}
    word_ids = {word.get('id') for word in words}
    if len(note_ids) != len(notes) or None in note_ids:
        issue('invalid_note_ids', 'notes')
    if len(word_ids) != len(words) or None in word_ids:
        issue('invalid_word_ids', 'lyricsDocument.syllables')
    for note in notes:
        start, end = note.get('startSample', -1), note.get('endSample', -1)
        if not 0 <= start < end <= limit:
            issue('note_outside_audio', 'notes', id=note.get('id'), startSample=start,
                  endSample=end, audioEndSample=limit)
    for word in words:
        if not word.get('attachedNoteIds') and word.get('kind') != 'PLACEHOLDER':
            issue('unlinked_word', 'lyricsDocument.syllables', id=word.get('id'))
        for note_id in word.get('attachedNoteIds', []):
            if note_id not in note_ids:
                issue('missing_note_link', 'lyricsDocument.syllables', id=word.get('id'), noteId=note_id)
    refined = build_refined_output(project)
    alignment = refined.get('validation', {})
    if alignment.get('lyricsMissing'):
        issue('lyrics_missing_for_vocal_score', 'lyricsDocument.syllables', noteCount=len(notes))
    if alignment.get('notesMissing'):
        issue('notes_missing_for_audio', 'notes', audioDuration=audio.get('durationSeconds'))
    if alignment.get('sharedNoteWordCount'):
        issue('multiple_words_on_one_note', 'lyricsDocument.syllables',
              count=alignment['sharedNoteWordCount'],
              examples=alignment.get('sharedNoteWords', [])[:12])
    if alignment.get('timingMismatchCount'):
        issue('lyric_note_timing_drift', 'lyricsDocument.syllables',
              count=alignment['timingMismatchCount'],
              examples=alignment.get('timingMismatchSamples', [])[:12])
    return {'sessionId': manifest.get('sessionId'), 'revision': project.get('revision'),
            'audio': audio, 'noteCount': len(notes), 'uniqueNoteCount': len(note_ids),
            'wordCount': len(words), 'uniqueWordCount': len(word_ids),
            'barCount': refined.get('timeline', {}).get('barCount'),
            'alignmentStatus': alignment.get('status'),
            'tempoMap': project.get('project', {}).get('tempoMap', []), 'issues': issues}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('session_dir', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = json.dumps(audit_session(args.session_dir), ensure_ascii=False, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result, encoding='utf-8')
    else:
        print(result)


if __name__ == '__main__':
    main()
