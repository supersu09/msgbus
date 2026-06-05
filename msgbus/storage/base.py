"""存储层抽象接口"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from msgbus.models.channel_config import ChannelConfig
from msgbus.models.history import HistoryRecord


class Storage(ABC):
    """持久化存储抽象基类。"""

    @abstractmethod
    def save_channel(self, name: str, config: ChannelConfig) -> None: ...

    @abstractmethod
    def get_channel(self, name: str) -> Optional[ChannelConfig]: ...

    @abstractmethod
    def list_channels(self) -> list[ChannelConfig]: ...

    @abstractmethod
    def delete_channels(self, names: list[str]) -> int: ...

    @abstractmethod
    def save_history(self, record: HistoryRecord) -> None: ...

    @abstractmethod
    def query_history(
        self,
        page: int = 1,
        page_size: int = 20,
        query: Optional[str] = None,
        type_filter: Optional[str] = None,
        from_filter: Optional[str] = None,
    ) -> tuple[list[HistoryRecord], int]: ...

    @abstractmethod
    def close(self) -> None: ...
