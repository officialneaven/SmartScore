"""
ScoreLocal V5.4 — Database-backed stores for timestamp-links and SheetSage2 jobs.
Replaces in-memory dicts in server.py with persistent SQLite storage.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from schemas import (
    TimestampAnchor, ChordLink, NoteLink, WordLink, TimestampLinkGroup,
)

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "local_data" / "scorelocal_v54.db"


class DatabaseStore:
    """SQLite-backed store for timestamp-links and SheetSage2 async jobs."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS timestamp_anchors (
                    id TEXT PRIMARY KEY,
                    timestamp_seconds REAL NOT NULL,
                    audio_source_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chord_links (
                    id TEXT PRIMARY KEY,
                    timestamp_anchor_id TEXT NOT NULL,
                    symbol TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'USER_EDIT',
                    is_editable INTEGER NOT NULL DEFAULT 1,
                    order_index INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (timestamp_anchor_id) REFERENCES timestamp_anchors(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS note_links (
                    id TEXT PRIMARY KEY,
                    timestamp_anchor_id TEXT NOT NULL,
                    midi INTEGER NOT NULL,
                    confidence REAL NOT NULL DEFAULT 1.0,
                    volume REAL NOT NULL DEFAULT 0.0,
                    is_vocal_melody INTEGER NOT NULL DEFAULT 0,
                    slur_group_id TEXT,
                    is_editable INTEGER NOT NULL DEFAULT 1,
                    order_index INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (timestamp_anchor_id) REFERENCES timestamp_anchors(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS word_links (
                    id TEXT PRIMARY KEY,
                    timestamp_anchor_id TEXT NOT NULL,
                    text TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'USER_PASTE',
                    is_editable INTEGER NOT NULL DEFAULT 1,
                    order_index INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (timestamp_anchor_id) REFERENCES timestamp_anchors(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS timestamp_link_groups (
                    id TEXT PRIMARY KEY,
                    timestamp_anchor_id TEXT NOT NULL,
                    chord_link_id TEXT,
                    word_link_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (timestamp_anchor_id) REFERENCES timestamp_anchors(id) ON DELETE CASCADE,
                    FOREIGN KEY (chord_link_id) REFERENCES chord_links(id) ON DELETE SET NULL,
                    FOREIGN KEY (word_link_id) REFERENCES word_links(id) ON DELETE SET NULL
                );
                CREATE TABLE IF NOT EXISTS group_note_links (
                    group_id TEXT NOT NULL,
                    note_link_id TEXT NOT NULL,
                    position INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (group_id, note_link_id),
                    FOREIGN KEY (group_id) REFERENCES timestamp_link_groups(id) ON DELETE CASCADE,
                    FOREIGN KEY (note_link_id) REFERENCES note_links(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS sheetsage2_jobs (
                    job_id TEXT PRIMARY KEY,
                    session_id TEXT,
                    audio_path TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    result_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_groups_anchor ON timestamp_link_groups(timestamp_anchor_id);
                CREATE INDEX IF NOT EXISTS idx_jobs_status ON sheetsage2_jobs(status);
                CREATE INDEX IF NOT EXISTS idx_anchors_audio ON timestamp_anchors(audio_source_id);
                """
            )
            conn.commit()

    # ------------------------------------------------------------------
    # TimestampAnchor
    # ------------------------------------------------------------------
    def create_anchor(self, anchor: TimestampAnchor) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO timestamp_anchors
                   (id, timestamp_seconds, audio_source_id, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    anchor.id,
                    anchor.timestamp_seconds,
                    anchor.audio_source_id,
                    anchor.created_at,
                    anchor.updated_at,
                ),
            )
            conn.commit()

    def get_anchor(self, anchor_id: str) -> Optional[TimestampAnchor]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM timestamp_anchors WHERE id = ?", (anchor_id,)
            ).fetchone()
            if not row:
                return None
            return TimestampAnchor(
                id=row["id"],
                timestamp_seconds=row["timestamp_seconds"],
                audio_source_id=row["audio_source_id"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )

    def update_anchor(self, anchor: TimestampAnchor) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """UPDATE timestamp_anchors
                   SET timestamp_seconds = ?, audio_source_id = ?, updated_at = ?
                   WHERE id = ?""",
                (
                    anchor.timestamp_seconds,
                    anchor.audio_source_id,
                    anchor.updated_at,
                    anchor.id,
                ),
            )
            conn.commit()

    def delete_anchor(self, anchor_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM timestamp_anchors WHERE id = ?", (anchor_id,))
            conn.commit()

    def list_anchors_by_audio(self, audio_source_id: str) -> list[TimestampAnchor]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT * FROM timestamp_anchors
                   WHERE audio_source_id = ?
                   ORDER BY timestamp_seconds""",
                (audio_source_id,),
            ).fetchall()
            return [
                TimestampAnchor(
                    id=r["id"],
                    timestamp_seconds=r["timestamp_seconds"],
                    audio_source_id=r["audio_source_id"],
                    created_at=r["created_at"],
                    updated_at=r["updated_at"],
                )
                for r in rows
            ]

    # ------------------------------------------------------------------
    # ChordLink
    # ------------------------------------------------------------------
    def create_chord_link(self, chord: ChordLink) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO chord_links
                   (id, timestamp_anchor_id, symbol, source, is_editable, order_index)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    chord.id,
                    chord.timestamp_anchor_id,
                    chord.symbol,
                    chord.source,
                    1 if chord.is_editable else 0,
                    chord.order_index,
                ),
            )
            conn.commit()

    def get_chord_link(self, chord_id: str) -> Optional[ChordLink]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM chord_links WHERE id = ?", (chord_id,)
            ).fetchone()
            if not row:
                return None
            return ChordLink(
                id=row["id"],
                timestamp_anchor_id=row["timestamp_anchor_id"],
                symbol=row["symbol"],
                source=row["source"],
                is_editable=bool(row["is_editable"]),
                order_index=row["order_index"],
            )

    def update_chord_link(self, chord: ChordLink) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """UPDATE chord_links
                   SET symbol = ?, source = ?, is_editable = ?, order_index = ?
                   WHERE id = ?""",
                (
                    chord.symbol,
                    chord.source,
                    1 if chord.is_editable else 0,
                    chord.order_index,
                    chord.id,
                ),
            )
            conn.commit()

    def delete_chord_link(self, chord_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM chord_links WHERE id = ?", (chord_id,))
            conn.commit()

    # ------------------------------------------------------------------
    # NoteLink
    # ------------------------------------------------------------------
    def create_note_link(self, note: NoteLink) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO note_links
                   (id, timestamp_anchor_id, midi, confidence, volume, is_vocal_melody,
                    slur_group_id, is_editable, order_index)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    note.id,
                    note.timestamp_anchor_id,
                    note.midi,
                    note.confidence,
                    note.volume,
                    1 if note.is_vocal_melody else 0,
                    note.slur_group_id,
                    1 if note.is_editable else 0,
                    note.order_index,
                ),
            )
            conn.commit()

    def get_note_link(self, note_id: str) -> Optional[NoteLink]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM note_links WHERE id = ?", (note_id,)
            ).fetchone()
            if not row:
                return None
            return NoteLink(
                id=row["id"],
                timestamp_anchor_id=row["timestamp_anchor_id"],
                midi=row["midi"],
                confidence=row["confidence"],
                volume=row["volume"],
                is_vocal_melody=bool(row["is_vocal_melody"]),
                slur_group_id=row["slur_group_id"],
                is_editable=bool(row["is_editable"]),
                order_index=row["order_index"],
            )

    def update_note_link(self, note: NoteLink) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """UPDATE note_links
                   SET midi = ?, confidence = ?, volume = ?, is_vocal_melody = ?,
                       slur_group_id = ?, is_editable = ?, order_index = ?
                   WHERE id = ?""",
                (
                    note.midi,
                    note.confidence,
                    note.volume,
                    1 if note.is_vocal_melody else 0,
                    note.slur_group_id,
                    1 if note.is_editable else 0,
                    note.order_index,
                    note.id,
                ),
            )
            conn.commit()

    def delete_note_link(self, note_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM note_links WHERE id = ?", (note_id,))
            conn.commit()

    def list_notes_by_anchor(self, anchor_id: str) -> list[NoteLink]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT * FROM note_links
                   WHERE timestamp_anchor_id = ?
                   ORDER BY order_index""",
                (anchor_id,),
            ).fetchall()
            return [
                NoteLink(
                    id=r["id"],
                    timestamp_anchor_id=r["timestamp_anchor_id"],
                    midi=r["midi"],
                    confidence=r["confidence"],
                    volume=r["volume"],
                    is_vocal_melody=bool(r["is_vocal_melody"]),
                    slur_group_id=r["slur_group_id"],
                    is_editable=bool(r["is_editable"]),
                    order_index=r["order_index"],
                )
                for r in rows
            ]

    # ------------------------------------------------------------------
    # WordLink
    # ------------------------------------------------------------------
    def create_word_link(self, word: WordLink) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO word_links
                   (id, timestamp_anchor_id, text, source, is_editable, order_index)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    word.id,
                    word.timestamp_anchor_id,
                    word.text,
                    word.source,
                    1 if word.is_editable else 0,
                    word.order_index,
                ),
            )
            conn.commit()

    def get_word_link(self, word_id: str) -> Optional[WordLink]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM word_links WHERE id = ?", (word_id,)
            ).fetchone()
            if not row:
                return None
            return WordLink(
                id=row["id"],
                timestamp_anchor_id=row["timestamp_anchor_id"],
                text=row["text"],
                source=row["source"],
                is_editable=bool(row["is_editable"]),
                order_index=row["order_index"],
            )

    def update_word_link(self, word: WordLink) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """UPDATE word_links
                   SET text = ?, source = ?, is_editable = ?, order_index = ?
                   WHERE id = ?""",
                (
                    word.text,
                    word.source,
                    1 if word.is_editable else 0,
                    word.order_index,
                    word.id,
                ),
            )
            conn.commit()

    def delete_word_link(self, word_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM word_links WHERE id = ?", (word_id,))
            conn.commit()

    # ------------------------------------------------------------------
    # TimestampLinkGroup
    # ------------------------------------------------------------------
    def create_group(
        self, group: TimestampLinkGroup, note_ids: list[str]
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO timestamp_link_groups
                   (id, timestamp_anchor_id, chord_link_id, word_link_id, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    group.id,
                    group.timestamp_anchor_id,
                    group.chord_link_id,
                    group.word_link_id,
                    group.created_at,
                    group.updated_at,
                ),
            )
            for pos, note_id in enumerate(note_ids):
                conn.execute(
                    """INSERT INTO group_note_links
                       (group_id, note_link_id, position)
                       VALUES (?, ?, ?)""",
                    (group.id, note_id, pos),
                )
            conn.commit()

    def get_group_full(self, group_id: str) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM timestamp_link_groups WHERE id = ?", (group_id,)
            ).fetchone()
            if not row:
                return None
            group = TimestampLinkGroup(
                id=row["id"],
                timestamp_anchor_id=row["timestamp_anchor_id"],
                chord_link_id=row["chord_link_id"],
                note_link_ids=[],
                word_link_id=row["word_link_id"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
            note_rows = conn.execute(
                """SELECT note_link_id FROM group_note_links
                   WHERE group_id = ? ORDER BY position""",
                (group_id,),
            ).fetchall()
            group.note_link_ids = [r["note_link_id"] for r in note_rows]

            anchor = self.get_anchor(group.timestamp_anchor_id)
            chord = (
                self.get_chord_link(group.chord_link_id)
                if group.chord_link_id
                else None
            )
            word = (
                self.get_word_link(group.word_link_id)
                if group.word_link_id
                else None
            )
            notes = [self.get_note_link(nid) for nid in group.note_link_ids]
            notes = [n for n in notes if n is not None]

            return {
                "group": group,
                "anchor": anchor,
                "chord": chord,
                "notes": notes,
                "word": word,
            }

    def update_group_links(
        self,
        group_id: str,
        chord_link_id: Optional[str] = None,
        word_link_id: Optional[str] = None,
    ) -> bool:
        fields = []
        values: list = []
        if chord_link_id is not None:
            fields.append("chord_link_id = ?")
            values.append(chord_link_id)
        if word_link_id is not None:
            fields.append("word_link_id = ?")
            values.append(word_link_id)
        fields.append("updated_at = ?")
        values.append(datetime.now(timezone.utc).isoformat())
        values.append(group_id)

        if not fields:
            return False

        with self._lock, self._connect() as conn:
            conn.execute(
                f"UPDATE timestamp_link_groups SET {', '.join(fields)} WHERE id = ?",
                values,
            )
            conn.commit()
        return True

    def set_group_notes(self, group_id: str, note_ids: list[str]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "DELETE FROM group_note_links WHERE group_id = ?", (group_id,)
            )
            for pos, note_id in enumerate(note_ids):
                conn.execute(
                    """INSERT INTO group_note_links
                       (group_id, note_link_id, position)
                       VALUES (?, ?, ?)""",
                    (group_id, note_id, pos),
                )
            conn.execute(
                "UPDATE timestamp_link_groups SET updated_at = ? WHERE id = ?",
                (datetime.now(timezone.utc).isoformat(), group_id),
            )
            conn.commit()

    def delete_group(self, group_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM timestamp_link_groups WHERE id = ?", (group_id,)
            )
            conn.execute(
                "DELETE FROM group_note_links WHERE group_id = ?", (group_id,)
            )
            conn.commit()
            return cur.rowcount > 0

    def list_groups(
        self, audio_source_id: Optional[str] = None
    ) -> list[dict]:
        with self._connect() as conn:
            if audio_source_id:
                rows = conn.execute(
                    """SELECT g.id FROM timestamp_link_groups g
                       JOIN timestamp_anchors a ON g.timestamp_anchor_id = a.id
                       WHERE a.audio_source_id = ?
                       ORDER BY g.created_at""",
                    (audio_source_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id FROM timestamp_link_groups ORDER BY created_at"
                ).fetchall()
            result = []
            for r in rows:
                g = self.get_group_full(r["id"])
                if g:
                    result.append(g)
            return result

    # ------------------------------------------------------------------
    # SheetSage2 async jobs
    # ------------------------------------------------------------------
    def create_job(
        self, job_id: str, audio_path: str, session_id: Optional[str] = None
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """INSERT INTO sheetsage2_jobs
                   (job_id, session_id, audio_path, status, result_json, error,
                    created_at, updated_at)
                   VALUES (?, ?, ?, 'pending', NULL, NULL, ?, ?)""",
                (job_id, session_id, audio_path, now, now),
            )
            conn.commit()

    def get_job(self, job_id: str) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sheetsage2_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            if not row:
                return None
            return {
                "job_id": row["job_id"],
                "session_id": row["session_id"],
                "audio_path": row["audio_path"],
                "status": row["status"],
                "result_json": row["result_json"],
                "error": row["error"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }

    def update_job_status(
        self,
        job_id: str,
        status: str,
        result_json: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """UPDATE sheetsage2_jobs
                   SET status = ?, result_json = ?, error = ?, updated_at = ?
                   WHERE job_id = ?""",
                (status, result_json, error, now, job_id),
            )
            conn.commit()

    def delete_job(self, job_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM sheetsage2_jobs WHERE job_id = ?", (job_id,)
            )
            conn.commit()
            return cur.rowcount > 0


# Singleton instance
db_store = DatabaseStore()
