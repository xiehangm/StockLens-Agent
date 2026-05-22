from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class StorageRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.is_postgres = database_url.startswith(("postgresql://", "postgres://"))
        self.placeholder = "%s" if self.is_postgres else "?"

    @contextmanager
    def connect(self) -> Iterator[Any]:
        if self.is_postgres:
            import psycopg
            from psycopg.rows import dict_row

            with psycopg.connect(self.database_url, row_factory=dict_row) as conn:
                yield conn
        else:
            db_path = self._sqlite_path()
            db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    def _sqlite_path(self) -> Path:
        if self.database_url.startswith("sqlite:///"):
            return Path(self.database_url.replace("sqlite:///", "", 1))
        return Path("./data/stock_agent.db")

    def init_schema(self) -> None:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                symbol TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS market_snapshots (
                id TEXT PRIMARY KEY,
                symbol TEXT NOT NULL,
                provider TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS analysis_reports (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                symbol TEXT,
                summary TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
        ]
        with self.connect() as conn:
            cur = conn.cursor()
            for statement in statements:
                cur.execute(statement)
            conn.commit()

    def create_conversation(self, title: str, symbol: str | None = None) -> str:
        conversation_id = str(uuid.uuid4())
        now = utc_now()
        sql = f"""
            INSERT INTO conversations (id, title, symbol, created_at, updated_at)
            VALUES ({self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder})
        """
        self._execute(sql, (conversation_id, title, symbol, now, now))
        return conversation_id

    def touch_conversation(self, conversation_id: str) -> None:
        sql = f"UPDATE conversations SET updated_at = {self.placeholder} WHERE id = {self.placeholder}"
        self._execute(sql, (utc_now(), conversation_id))

    def save_message(self, conversation_id: str, role: str, content: str) -> str:
        message_id = str(uuid.uuid4())
        sql = f"""
            INSERT INTO messages (id, conversation_id, role, content, created_at)
            VALUES ({self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder})
        """
        self._execute(sql, (message_id, conversation_id, role, content, utc_now()))
        self.touch_conversation(conversation_id)
        return message_id

    def save_market_snapshot(self, symbol: str, provider: str, payload: dict[str, Any]) -> str:
        snapshot_id = str(uuid.uuid4())
        sql = f"""
            INSERT INTO market_snapshots (id, symbol, provider, payload, created_at)
            VALUES ({self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder})
        """
        self._execute(
            sql,
            (snapshot_id, symbol.upper(), provider, json.dumps(payload, ensure_ascii=False), utc_now()),
        )
        return snapshot_id

    def save_analysis_report(
        self,
        conversation_id: str,
        symbol: str | None,
        summary: str,
        payload: dict[str, Any],
    ) -> str:
        report_id = str(uuid.uuid4())
        sql = f"""
            INSERT INTO analysis_reports (id, conversation_id, symbol, summary, payload, created_at)
            VALUES ({self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder}, {self.placeholder})
        """
        self._execute(
            sql,
            (
                report_id,
                conversation_id,
                symbol.upper() if symbol else None,
                summary,
                json.dumps(payload, ensure_ascii=False),
                utc_now(),
            ),
        )
        return report_id

    def latest_dashboard(self) -> dict[str, Any]:
        with self.connect() as conn:
            cur = conn.cursor()
            counts = {
                "conversations": self._scalar(cur, "SELECT COUNT(*) AS count FROM conversations"),
                "messages": self._scalar(cur, "SELECT COUNT(*) AS count FROM messages"),
                "snapshots": self._scalar(cur, "SELECT COUNT(*) AS count FROM market_snapshots"),
                "reports": self._scalar(cur, "SELECT COUNT(*) AS count FROM analysis_reports"),
            }
            conversations = self._fetchall(
                cur,
                "SELECT id, title, symbol, created_at, updated_at FROM conversations ORDER BY updated_at DESC LIMIT 10",
            )
            reports = self._fetchall(
                cur,
                "SELECT id, conversation_id, symbol, summary, created_at FROM analysis_reports ORDER BY created_at DESC LIMIT 10",
            )
            snapshots = self._fetchall(
                cur,
                "SELECT id, symbol, provider, payload, created_at FROM market_snapshots ORDER BY created_at DESC LIMIT 10",
            )
        for item in snapshots:
            item["payload"] = json.loads(item["payload"])
        return {
            "counts": counts,
            "conversations": conversations,
            "reports": reports,
            "snapshots": snapshots,
        }

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        sql = f"SELECT id, title, symbol, created_at, updated_at FROM conversations WHERE id = {self.placeholder}"
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(sql, (conversation_id,))
            row = cur.fetchone()
            if not row:
                return None
            conversation = self._row_to_dict(row)
            cur.execute(
                f"""
                SELECT id, role, content, created_at
                FROM messages
                WHERE conversation_id = {self.placeholder}
                ORDER BY created_at ASC
                """,
                (conversation_id,),
            )
            conversation["messages"] = [self._row_to_dict(item) for item in cur.fetchall()]
            return conversation

    def _execute(self, sql: str, params: tuple[Any, ...]) -> None:
        with self.connect() as conn:
            cur = conn.cursor()
            cur.execute(sql, params)
            conn.commit()

    def _scalar(self, cur: Any, sql: str) -> int:
        cur.execute(sql)
        row = cur.fetchone()
        if row is None:
            return 0
        data = self._row_to_dict(row)
        return int(data.get("count", 0))

    def _fetchall(self, cur: Any, sql: str) -> list[dict[str, Any]]:
        cur.execute(sql)
        return [self._row_to_dict(row) for row in cur.fetchall()]

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        if isinstance(row, dict):
            return dict(row)
        return dict(row)

