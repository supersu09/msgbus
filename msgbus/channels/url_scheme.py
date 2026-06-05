"""URL Scheme 消息通道

通过拼接 URL 并发起 HTTP 请求的方式转发消息。
原 Android 版使用 Intent 打开 URL，这里改为直接 HTTP 请求。
"""
from __future__ import annotations

import logging
import time
import urllib.parse
from dataclasses import dataclass
from typing import ClassVar

import requests

from msgbus.channels.base import BaseChannel
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)


@dataclass
class UrlSchemeChannel(BaseChannel):
    """URL Scheme 通道。

    将消息内容替换到 URL 模板中并发起 GET 请求。

    配置：
        url_template: URL 模板，支持占位符：
            [from], [content], [msg], [org_content],
            [device_mark], [app_version], [title],
            [card_slot], [receive_time], [timestamp]

    注意：原 SmsForwarder 使用 Android Intent 打开 URL，
    Python 版改为 HTTP GET 请求。如果你的 URL Scheme 是
    纯 scheme:// 协议（如 alipays://），需要自行处理。
    """

    CHANNEL_NAME: ClassVar[str] = "url_scheme"

    url_template: str = ""

    def send(self, message: Message) -> SendResult:
        ts = str(int(time.time()))
        receive_time = message.date.strftime("%Y-%m-%d %H:%M:%S")

        url = (
            self.url_template.replace("[from]", urllib.parse.quote(message.from_, safe=""))
            .replace("[content]", urllib.parse.quote(message.content, safe=""))
            .replace("[msg]", urllib.parse.quote(message.content, safe=""))
            .replace("[org_content]", urllib.parse.quote(message.content, safe=""))
            .replace("[receive_time]", urllib.parse.quote(receive_time, safe=""))
            .replace("[timestamp]", ts)
            .replace("\n", "%0A")
        )

        self._log_send(url, "GET")

        try:
            resp = requests.get(url, timeout=10, verify=self.ssl_verify)
            success = resp.status_code < 400
            return SendResult(
                success=success,
                message="ok" if success else f"HTTP {resp.status_code}",
                raw_response=resp.text,
                channel_name=self.CHANNEL_NAME,
            )
        except Exception as exc:
            logger.exception("[%s] send failed", self.CHANNEL_NAME)
            return SendResult(
                success=False,
                message=self.wrap_error(exc, self.CHANNEL_NAME),
                channel_name=self.CHANNEL_NAME,
            )
