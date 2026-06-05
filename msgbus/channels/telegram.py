"""Telegram Bot 消息通道"""
from __future__ import annotations

import logging
import urllib.parse
from dataclasses import dataclass
from typing import ClassVar, Optional

import requests

from msgbus.channels.base import BaseChannel
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)


@dataclass
class TelegramChannel(BaseChannel):
    """Telegram Bot 通道。

    通过 Telegram Bot API 发送消息。

    配置：
        api_token:           Bot Token 或完整的 API 地址（必填）
        chat_id:             接收消息的 Chat ID（必填）
        method:              GET | POST，默认 POST
        parse_mode:          TEXT | HTML | MarkdownV2，默认 HTML
        message_thread_id:   话题消息线程 ID（可选，用于超级群组话题）
        proxy_host:          代理地址（可选）
        proxy_port:          代理端口（可选）
        proxy_type:          http | socks5，默认 http
        proxy_username:      代理用户名（可选）
        proxy_password:      代理密码（可选）
        title_template:       标题模板（可选，支持 {{MSG_TITLE}} 等占位符）
        content_template:     内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
    """

    CHANNEL_NAME: ClassVar[str] = "telegram"

    api_token: str = ""
    chat_id: str = ""
    method: str = "POST"
    parse_mode: str = "HTML"
    message_thread_id: str = ""
    proxy_host: str = ""
    proxy_port: str = ""
    proxy_type: str = "http"
    proxy_username: str = ""
    proxy_password: str = ""
    title_template: str = ""
    content_template: str = ""

    def send(self, message: Message) -> SendResult:
        content = message.render(self.content_template) if self.content_template else message.content

        # 构造 API URL
        url = (
            self.api_token
            if self.api_token.startswith("http")
            else f"https://api.telegram.org/bot{self.api_token}/sendMessage"
        )

        # 构造代理
        proxies = self._build_proxies()

        if self.method.upper() == "GET":
            params = {
                "chat_id": self.chat_id,
                "text": content,
            }
            if self.parse_mode and self.parse_mode != "TEXT":
                params["parse_mode"] = self.parse_mode
            if self.message_thread_id:
                params["message_thread_id"] = self.message_thread_id

            query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
            sep = "&" if "?" in url else "?"
            full_url = f"{url}{sep}{query}"
            self._log_send(full_url, "GET")

            try:
                resp = requests.get(full_url, proxies=proxies, timeout=10, verify=self.ssl_verify)
                return self._handle_response(resp)
            except Exception as exc:
                logger.exception("[%s] send failed", self.CHANNEL_NAME)
                return SendResult(
                    success=False,
                    message=self.wrap_error(exc, self.CHANNEL_NAME),
                    channel_name=self.CHANNEL_NAME,
                )
        else:
            # POST 模式
            body: dict = {
                "chat_id": self.chat_id,
                "text": content,
                "disable_web_page_preview": True,
            }
            if self.parse_mode and self.parse_mode != "TEXT":
                body["parse_mode"] = self.parse_mode
            if self.message_thread_id:
                body["message_thread_id"] = self.message_thread_id

            import json
            body_str = json.dumps(body, ensure_ascii=False)
            self._log_send(url, body_str)

            try:
                resp = requests.post(
                    url,
                    data=body_str.encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    proxies=proxies,
                    timeout=10,
                    verify=self.ssl_verify,
                )
                return self._handle_response(resp)
            except Exception as exc:
                logger.exception("[%s] send failed", self.CHANNEL_NAME)
                return SendResult(
                    success=False,
                    message=self.wrap_error(exc, self.CHANNEL_NAME),
                    channel_name=self.CHANNEL_NAME,
                )

    def _handle_response(self, resp: requests.Response) -> SendResult:
        try:
            resp.raise_for_status()
            data = resp.json()
            success = data.get("ok") is True
            return SendResult(
                success=success,
                message="ok" if success else data.get("description", "unknown error"),
                raw_response=resp.text,
                channel_name=self.CHANNEL_NAME,
            )
        except Exception as exc:
            return SendResult(
                success=False,
                message=self.wrap_error(exc, self.CHANNEL_NAME),
                raw_response=resp.text if resp else None,
                channel_name=self.CHANNEL_NAME,
            )

    def _build_proxies(self) -> Optional[dict]:
        if not self.proxy_host or not self.proxy_port:
            return None
        scheme = "socks5h" if self.proxy_type.lower() == "socks5" else "http"
        auth = ""
        if self.proxy_username:
            auth = f"{urllib.parse.quote(self.proxy_username, safe='')}:{urllib.parse.quote(self.proxy_password, safe='')}@"
        return {
            "http": f"{scheme}://{auth}{self.proxy_host}:{self.proxy_port}",
            "https": f"{scheme}://{auth}{self.proxy_host}:{self.proxy_port}",
        }
