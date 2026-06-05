"""SQLite 存储后端"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
from datetime import datetime
from typing import Optional

from msgbus.crypto import decrypt_config, decrypt_field, encrypt_config, encrypt_field
from msgbus.models.channel_config import ChannelConfig
from msgbus.models.history import HistoryRecord
from msgbus.storage.base import Storage

logger = logging.getLogger(__name__)


class SqliteStorage(Storage):
    """SQLite 存储。"""

    def __init__(self, db_path: str) -> None:
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS channels (
                name TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                config_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_name TEXT NOT NULL,
                channel_type TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                content TEXT NOT NULL DEFAULT '',
                from_ TEXT NOT NULL DEFAULT '',
                success INTEGER NOT NULL DEFAULT 0,
                error_message TEXT NOT NULL DEFAULT '',
                elapsed_ms REAL NOT NULL DEFAULT 0,
                raw_response TEXT,
                created_at TEXT NOT NULL
            );
        """)
        self._conn.commit()

    def save_channel(self, name: str, config: ChannelConfig) -> None:
        encrypted = encrypt_config(config.config)
        config_json = json.dumps(encrypted, ensure_ascii=False)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._conn.execute(
            "INSERT OR REPLACE INTO channels (name, type, config_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (name, config.type, config_json, config.created_at, now),
        )
        self._conn.commit()

    def get_channel(self, name: str) -> Optional[ChannelConfig]:
        row = self._conn.execute("SELECT * FROM channels WHERE name = ?", (name,)).fetchone()
        if not row:
            return None
        config = json.loads(row["config_json"])
        return ChannelConfig(
            name=row["name"],
            type=row["type"],
            config=decrypt_config(config),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_channels(self) -> list[ChannelConfig]:
        rows = self._conn.execute("SELECT * FROM channels ORDER BY created_at").fetchall()
        result = []
        for row in rows:
            config = json.loads(row["config_json"])
            result.append(ChannelConfig(
                name=row["name"],
                type=row["type"],
                config=decrypt_config(config),
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            ))
        return result

    def delete_channels(self, names: list[str]) -> int:
        placeholders = ",".join("?" for _ in names)
        cursor = self._conn.execute(f"DELETE FROM channels WHERE name IN ({placeholders})", names)
        self._conn.commit()
        return cursor.rowcount

    def save_history(self, record: HistoryRecord) -> None:
        content_enc = encrypt_field(record.content) if record.content else ""
        self._conn.execute(
            "INSERT INTO history (channel_name, channel_type, title, content, from_, success, error_message, elapsed_ms, raw_response, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record.channel_name,
                record.channel_type,
                record.title,
                content_enc,
                record.from_,
                1 if record.success else 0,
                record.error_message,
                record.elapsed_ms,
                record.raw_response,
                record.created_at,
            ),
        )
        self._conn.commit()

    def query_history(
        self,
        page: int = 1,
        page_size: int = 20,
        query: Optional[str] = None,
        type_filter: Optional[str] = None,
        from_filter: Optional[str] = None,
    ) -> tuple[list[HistoryRecord], int]:
        conditions = []
        params: list = []

        if query:
            conditions.append("(title LIKE ? OR from_ LIKE ?)")
            params.extend([f"%{query}%", f"%{query}%"])

        if type_filter == "success":
            conditions.append("success = 1")
        elif type_filter == "error":
            conditions.append("success = 0")

        if from_filter:
            conditions.append("from_ = ?")
            params.append(from_filter)

        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""

        count_row = self._conn.execute(f"SELECT COUNT(*) as cnt FROM history{where}", params).fetchone()
        total = count_row["cnt"]

        offset = (page - 1) * page_size
        rows = self._conn.execute(
            f"SELECT * FROM history{where} ORDER BY id DESC LIMIT ? OFFSET ?",
            params + [page_size, offset],
        ).fetchall()

        result = []
        for row in rows:
            result.append(HistoryRecord(
                id=row["id"],
                channel_name=row["channel_name"],
                channel_type=row["channel_type"],
                title=row["title"],
                content=decrypt_field(row["content"]),
                from_=row["from_"],
                success=bool(row["success"]),
                error_message=row["error_message"],
                elapsed_ms=row["elapsed_ms"],
                raw_response=row["raw_response"],
                created_at=row["created_at"],
            ))
        return result, total

    def close(self) -> None:
        self._conn.close()
