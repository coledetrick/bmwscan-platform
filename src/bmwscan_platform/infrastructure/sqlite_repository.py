from __future__ import annotations

import sqlite3
from pathlib import Path

from bmwscan_platform.core.contracts import SessionRepository


class SqliteSessionRepository(SessionRepository):
    """Local-first session storage; cloud sync will consume these immutable payloads."""

    def __init__(self, database: str | Path):
        self.database = str(database)
        self._migrate()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.database)
        conn.row_factory = sqlite3.Row
        return conn

    def _migrate(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS recording_sessions (
                    id TEXT PRIMARY KEY,
                    profile_key TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    source TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_started ON recording_sessions(started_at DESC)")

    def save(self, session_id: str, profile_key: str, started_at: str, ended_at: str | None,
             source: str, payload: str) -> None:
        with self._connect() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO recording_sessions
                (id, profile_key, started_at, ended_at, source, payload)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (session_id, profile_key, started_at, ended_at, source, payload))

    def list_sessions(self, limit: int = 100) -> list[dict[str, str | int | None]]:
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT id, profile_key, started_at, ended_at, source
                FROM recording_sessions ORDER BY started_at DESC LIMIT ?
            """, (limit,)).fetchall()
        return [dict(row) for row in rows]

    def load_payload(self, session_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload FROM recording_sessions WHERE id = ?", (session_id,)
            ).fetchone()
        return str(row["payload"]) if row is not None else None
