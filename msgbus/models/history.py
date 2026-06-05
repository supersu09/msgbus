"""发送历史记录模型"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class HistoryRecord:
    """发送历史记录。"""

    id: Optional[int] = None
    channel_name: str = ""
    channel_type: str = ""
    title: str = ""
    content: str = ""
    from_: str = ""
    success: bool = False
    error_message: str = ""
    elapsed_ms: float = 0
    raw_response: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
