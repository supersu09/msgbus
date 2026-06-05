"""Gotify 推送消息通道"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import ClassVar

import requests

from msgbus.channels.base import BaseChannel
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)


@dataclass
class GotifyChannel(BaseChannel):
    """Gotify 推送通道。

    向 Gotify 服务器发送消息通知。

    配置：
        server:          Gotify 服务器地址（必填，如 https://gotify.example.com/message?token=xxxxx）
        priority:        消息优先级（可选，默认为服务器默认值）
        title_template:  标题模板（可选）
        content_template: 内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
    """

    CHANNEL_NAME: ClassVar[str] = "gotify"

    server: str = ""
    priority: str = ""
    title_template: str = ""
    content_template: str = ""

    def send(self, message: Message) -> SendResult:
        title = message.render(self.title_template) if self.title_template else message.title
        content = message.render(self.content_template) if self.content_template else message.content

        url = self.server

        # 解析 Basic Auth（URL 中嵌入 user:pass@host）
        auth = None
        basic_auth_re = re.compile(r"^(https?://)([^:]+):([^@]+)@(.+)", re.IGNORECASE)
        m = basic_auth_re.match(url)
        if m:
            url = f"{m.group(1)}{m.group(4)}"
            auth = (m.group(2), m.group(3))

        params = {
            "title": title,
            "message": content,
        }
        if self.priority:
            params["priority"] = self.priority

        self._log_send(url, str(params))

        try:
            resp = requests.post(
                url,
                data=params,
                auth=auth,
                timeout=10,
                verify=self.ssl_verify,
            )
            resp.raise_for_status()
            data = resp.json()
            success = data.get("id") is not None
            return SendResult(
                success=success,
                message="ok" if success else data.get("error", "unknown error"),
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
