"""消息通道抽象基类"""
from __future__ import annotations

import json
import logging
import socket
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar

import requests

from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)


@dataclass
class BaseChannel(ABC):
    """所有消息通道的基类。

    子类只需要实现 send() 方法。
    配置通过构造函数传入，用 dataclass 字段声明。
    """

    CHANNEL_NAME: ClassVar[str] = "base"

    ssl_verify: bool = True

    @abstractmethod
    def send(self, message: Message) -> SendResult:
        """发送消息，返回发送结果。"""

    def _log_send(self, url: str, body: str) -> None:
        logger.debug("[%s] url=%s body=%s", self.CHANNEL_NAME, url, body)

    @staticmethod
    def wrap_error(exc: Exception, channel_name: str = "") -> str:
        """将异常包装为业务语义的错误消息。"""
        if isinstance(exc, requests.ConnectionError):
            return "无法连接到服务器，请检查网络或地址配置"
        if isinstance(exc, requests.Timeout):
            return "请求超时，服务器未在规定时间内响应"
        if isinstance(exc, requests.HTTPError):
            code = exc.response.status_code if exc.response else 0
            if code == 401:
                return "认证失败，请检查密钥或用户名密码"
            if 400 <= code < 500:
                return f"请求被服务器拒绝({code})"
            if 500 <= code < 600:
                return f"服务器内部错误({code})，请稍后重试"
            return f"HTTP 错误({code})"
        if isinstance(exc, json.JSONDecodeError):
            return "响应解析失败，服务器返回了非 JSON 格式数据"
        if isinstance(exc, socket.timeout):
            return "Socket 连接超时"
        if isinstance(exc, ConnectionRefusedError):
            return "连接被拒绝，请检查地址和端口"
        if isinstance(exc, OSError):
            return f"网络错误: {exc}"
        return f"发送失败: {exc}"
