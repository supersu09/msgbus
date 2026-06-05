"""JSON 文件存储后端"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from typing import Optional

from msgbus.crypto import decrypt_config, encrypt_config
from msgbus.models.channel_config import ChannelConfig
from msgbus.models.history import HistoryRecord
from msgbus.storage.base import Storage

logger = logging.getLogger(__name__)


class FileStorage(Storage):
    """JSON 文件存储。"""

    def __init__(self, base_dir: str) -> None:
        self._base_dir = base_dir
        self._channels_file = os.path.join(base_dir, "channels.json")
        self._history_file = os.path.join(base_dir, "history.json")
        os.makedirs(base_dir, exist_ok=True)

    def _read_json(self, path: str) -> dict | list:
        if not os.path.exists(path):
            return {}
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write_json(self, path: str, data: dict | list) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def save_channel(self, name: str, config: ChannelConfig) -> None:
        data = self._read_json(self._channels_file)
        if not isinstance(data, dict):
            data = {}
        channels = data.get("channels", {})
        encrypted_config = encrypt_config(config.config)
        channels[name] = {
            "type": config.type,
            "config": encrypted_config,
            "created_at": config.created_at,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        data["channels"] = channels
        self._write_json(self._channels_file, data)

    def get_channel(self, name: str) -> Optional[ChannelConfig]:
        data = self._read_json(self._channels_file)
        channels = data.get("channels", {})
        item = channels.get(name)
        if not item:
            return None
        return ChannelConfig(
            name=name,
            type=item.get("type", ""),
            config=decrypt_config(item.get("config", {})),
            created_at=item.get("created_at", ""),
            updated_at=item.get("updated_at", ""),
        )

    def list_channels(self) -> list[ChannelConfig]:
        data = self._read_json(self._channels_file)
        channels = data.get("channels", {})
        result = []
        for name, item in channels.items():
            result.append(ChannelConfig(
                name=name,
                type=item.get("type", ""),
                config=decrypt_config(item.get("config", {})),
                created_at=item.get("created_at", ""),
                updated_at=item.get("updated_at", ""),
            ))
        return result

    def delete_channels(self, names: list[str]) -> int:
        data = self._read_json(self._channels_file)
        channels = data.get("channels", {})
        deleted = 0
        for name in names:
            if name in channels:
                del channels[name]
                deleted += 1
        data["channels"] = channels
        self._write_json(self._channels_file, data)
        return deleted

    def save_history(self, record: HistoryRecord) -> None:
        data = self._read_json(self._history_file)
        if not isinstance(data, dict):
            data = {}
        records = data.get("records", [])
        from msgbus.crypto import encrypt_field
        records.append({
            "channel_name": record.channel_name,
            "channel_type": record.channel_type,
            "title": record.title,
            "content": encrypt_field(record.content) if record.content else "",
            "from_": record.from_,
            "success": record.success,
            "error_message": record.error_message,
            "elapsed_ms": record.elapsed_ms,
            "raw_response": record.raw_response,
            "created_at": record.created_at,
        })
        data["records"] = records
        self._write_json(self._history_file, data)

    def query_history(
        self,
        page: int = 1,
        page_size: int = 20,
        query: Optional[str] = None,
        type_filter: Optional[str] = None,
        from_filter: Optional[str] = None,
    ) -> tuple[list[HistoryRecord], int]:
        from msgbus.crypto import decrypt_field
        data = self._read_json(self._history_file)
        records = data.get("records", [])

        filtered = []
        for r in records:
            content = decrypt_field(r.get("content", ""))
            title = r.get("title", "")
            from_ = r.get("from_", "")

            if query and query.lower() not in f"{title} {content} {from_}".lower():
                continue
            if type_filter == "success" and not r.get("success", False):
                continue
            if type_filter == "error" and r.get("success", False):
                continue
            if from_filter and from_filter.lower() != from_.lower():
                continue

            filtered.append(HistoryRecord(
                channel_name=r.get("channel_name", ""),
                channel_type=r.get("channel_type", ""),
                title=title,
                content=content,
                from_=from_,
                success=r.get("success", False),
                error_message=r.get("error_message", ""),
                elapsed_ms=r.get("elapsed_ms", 0),
                raw_response=r.get("raw_response"),
                created_at=r.get("created_at", ""),
            ))

        total = len(filtered)
        start = (page - 1) * page_size
        end = start + page_size
        return filtered[start:end], total

    def close(self) -> None:
        pass
