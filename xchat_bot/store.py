from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._conn = sqlite3.connect(path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init()

    def _init(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS seen_events (
                conversation_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                PRIMARY KEY (conversation_id, event_id)
            );
            CREATE TABLE IF NOT EXISTS cursors (
                conversation_id TEXT PRIMARY KEY,
                pagination_token TEXT,
                bootstrapped INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS watched_conversations (
                conversation_id TEXT PRIMARY KEY,
                peer_user_id TEXT,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS messages_user_id ON messages(user_id, id);
            """
        )
        self._conn.commit()

    def seen(self, conversation_id: str, event_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM seen_events WHERE conversation_id = ? AND event_id = ?",
            (conversation_id, event_id),
        ).fetchone()
        return row is not None

    def mark_seen(self, conversation_id: str, event_id: str) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO seen_events(conversation_id, event_id) VALUES (?, ?)",
            (conversation_id, event_id),
        )
        self._conn.commit()

    def cursor(self, conversation_id: str) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT pagination_token, bootstrapped FROM cursors WHERE conversation_id = ?",
            (conversation_id,),
        ).fetchone()
        if not row:
            return {"pagination_token": None, "bootstrapped": False}
        return {
            "pagination_token": row["pagination_token"],
            "bootstrapped": bool(row["bootstrapped"]),
        }

    def set_cursor(
        self,
        conversation_id: str,
        pagination_token: str | None,
        bootstrapped: bool,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO cursors(conversation_id, pagination_token, bootstrapped)
            VALUES (?, ?, ?)
            ON CONFLICT(conversation_id) DO UPDATE SET
                pagination_token = excluded.pagination_token,
                bootstrapped = excluded.bootstrapped
            """,
            (conversation_id, pagination_token, int(bootstrapped)),
        )
        self._conn.commit()

    def watch_conversation(self, conversation_id: str, peer_user_id: str | None = None) -> None:
        cid = conversation_id.replace(":", "-")
        if not cid:
            return
        self._conn.execute(
            """
            INSERT INTO watched_conversations(conversation_id, peer_user_id, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(conversation_id) DO UPDATE SET
                peer_user_id = COALESCE(excluded.peer_user_id, watched_conversations.peer_user_id),
                updated_at = excluded.updated_at
            """,
            (cid, peer_user_id, _now()),
        )
        self._conn.commit()

    def watched_ids(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT conversation_id FROM watched_conversations ORDER BY updated_at DESC"
        ).fetchall()
        return [str(row["conversation_id"]) for row in rows]

    def peer_ids(self) -> list[str]:
        rows = self._conn.execute(
            """
            SELECT DISTINCT peer_user_id FROM watched_conversations
            WHERE peer_user_id IS NOT NULL AND peer_user_id != ''
            """
        ).fetchall()
        return [str(row["peer_user_id"]) for row in rows]

    def history(self, user_id: str, limit: int) -> list[dict[str, str]]:
        rows = self._conn.execute(
            """
            SELECT role, text FROM messages
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        return [{"role": str(row["role"]), "content": str(row["text"])} for row in reversed(rows)]

    def append(self, user_id: str, role: str, text: str) -> None:
        self._conn.execute(
            "INSERT INTO messages(user_id, role, text, created_at) VALUES (?, ?, ?, ?)",
            (user_id, role, text, _now()),
        )
        self._conn.commit()

    def clear_history(self, user_id: str) -> None:
        self._conn.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
