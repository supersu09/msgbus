"""发送结果数据模型"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class SendResult:
    """通道发送结果。"""

    success: bool = False
    message: str = ""
    raw_response: Optional[str] = None
    channel_name: str = ""
    elapsed_ms: float = 0
