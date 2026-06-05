"""飞书消息通道：Webhook 机器人 + 企业应用"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, ClassVar

import requests

from msgbus.channels.base import BaseChannel
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)

# 飞书 Webhook 机器人默认消息卡片模板
_DEFAULT_CARD = """{
    "config": {"wide_screen_mode": true},
    "elements": [
        {"fields": [
            {"is_short": true, "text": {"content": "**时间**\\n{{MSG_TIME}}", "tag": "lark_md"}},
            {"is_short": true, "text": {"content": "**来源**\\n{{MSG_FROM}}", "tag": "lark_md"}}
        ], "tag": "div"},
        {"tag": "div", "text": {"content": "{{MSG_CONTENT}}", "tag": "lark_md"}},
        {"tag": "hr"},
        {"elements": [{"content": "msgbus", "tag": "lark_md"}], "tag": "note"}
    ],
    "header": {"template": "turquoise", "title": {"content": "{{MSG_TITLE}}", "tag": "plain_text"}}
}"""


def _escape_json_value(s: str) -> str:
    """将字符串转为 JSON 安全的内部值（去掉首尾引号）。"""
    return json.dumps(s)[1:-1]


def _build_card(title: str, content: str, from_: str, time_str: str, custom_card: str = "") -> str:
    """构建消息卡片 JSON 字符串。模板内已对占位符做 JSON 转义，调用方直接拿字符串塞进 payload。"""
    template = custom_card.strip() if custom_card.strip() else _DEFAULT_CARD
    return (
        template.replace("{{MSG_TITLE}}", _escape_json_value(title))
        .replace("{{MSG_CONTENT}}", _escape_json_value(content))
        .replace("{{MSG_FROM}}", _escape_json_value(from_))
        .replace("{{MSG_TIME}}", _escape_json_value(time_str))
    )


# ────────────────────────────────────────────
# 飞书 Webhook 机器人
# ────────────────────────────────────────────

@dataclass
class FeishuChannel(BaseChannel):
    """飞书自定义 Webhook 机器人。

    配置：
        webhook:     Webhook 地址（必填）
        secret:      签名密钥（可选）
        msg_type:    interactive | text，默认 interactive
        title_template: 标题模板（可选）
        content_template: 内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
        message_card:   自定义卡片 JSON（可选）
    """

    CHANNEL_NAME: ClassVar[str] = "feishu"

    webhook: str = ""
    secret: str = ""
    msg_type: str = "interactive"
    title_template: str = ""
    content_template: str = ""
    message_card: str = ""

    def send(self, message: Message) -> SendResult:
        title = message.render(self.title_template) if self.title_template else message.title
        content = message.render(self.content_template) if self.content_template else message.content
        from_ = message.from_
        time_str = message.date.strftime("%Y-%m-%d %H:%M:%S")

        payload: dict[str, Any] = {}

        # 签名
        if self.secret:
            ts = int(time.time())
            string_to_sign = f"{ts}\n{self.secret}"
            sign = base64.b64encode(
                hmac.new(
                    string_to_sign.encode("utf-8"),
                    b"",
                    hashlib.sha256,
                ).digest()
            ).decode("utf-8")
            payload["timestamp"] = ts
            payload["sign"] = sign

        # 消息体
        if self.msg_type == "interactive":
            payload["msg_type"] = "interactive"
            card = _build_card(title, content, from_, time_str, self.message_card)
            payload["card"] = card
        else:
            payload["msg_type"] = "text"
            payload["content"] = {"text": content}

        body = json.dumps(payload, ensure_ascii=False)
        self._log_send(self.webhook, body)

        try:
            resp = requests.post(
                self.webhook,
                data=body.encode("utf-8"),
                headers={"Content-Type": "application/json"},
                timeout=10,
                verify=self.ssl_verify,
            )
            resp.raise_for_status()
            data = resp.json()
            success = data.get("code") == 0
            return SendResult(
                success=success,
                message="ok" if success else data.get("msg", "unknown error"),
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


# ────────────────────────────────────────────
# 飞书企业应用
# ────────────────────────────────────────────

@dataclass
class FeishuAppChannel(BaseChannel):
    """飞书企业自建应用消息。

    配置：
        app_id:          应用 ID（必填）
        app_secret:      应用 Secret（必填）
        receive_id:      接收者 ID（必填）
        receive_id_type: user_id | open_id | union_id | email | chat_id
        msg_type:        interactive | text，默认 interactive
        title_template:  标题模板（可选）
        content_template: 内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
        message_card:    自定义卡片 JSON（可选）
    """

    CHANNEL_NAME: ClassVar[str] = "feishu_app"

    app_id: str = ""
    app_secret: str = ""
    receive_id: str = ""
    receive_id_type: str = "user_id"
    msg_type: str = "interactive"
    title_template: str = ""
    content_template: str = ""
    message_card: str = ""

    # 缓存的 access_token
    _access_token: str = field(default="", repr=False, init=False)
    _token_expires: float = field(default=0.0, repr=False, init=False)

    def _get_token(self) -> str:
        if self._access_token and time.time() < self._token_expires:
            return self._access_token

        url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
        body = json.dumps({"app_id": self.app_id, "app_secret": self.app_secret})
        resp = requests.post(
            url,
            data=body.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            timeout=10,
            verify=self.ssl_verify,
        )
        resp.raise_for_status()
        data = resp.json()
        token = data.get("tenant_access_token", "")
        expire = data.get("expire", 7010)
        self._access_token = token
        self._token_expires = time.time() + expire - 120
        return token

    def send(self, message: Message) -> SendResult:
        try:
            token = self._get_token()
        except Exception as exc:
            return SendResult(success=False, message=f"get token failed: {exc}", channel_name=self.CHANNEL_NAME)

        url = f"https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type={self.receive_id_type}"
        title = message.render(self.title_template) if self.title_template else message.title
        content = message.render(self.content_template) if self.content_template else message.content

        if self.msg_type == "interactive":
            msg_content = {"text": content}
            if self.message_card.strip():
                msg_content = json.loads(
                    self.message_card.replace("{{MSG_TITLE}}", _escape_json_value(title))
                    .replace("{{MSG_CONTENT}}", _escape_json_value(content))
                )
            else:
                msg_content = {
                    "elements": [
                        {"tag": "markdown", "content": f"**{title}**\n--------------\n{content}"}
                    ]
                }
        else:
            msg_content = {"text": content}

        payload = {
            "receive_id": self.receive_id,
            "msg_type": self.msg_type,
            "content": json.dumps(msg_content, ensure_ascii=False),
        }
        body = json.dumps(payload, ensure_ascii=False)
        self._log_send(url, body)

        try:
            resp = requests.post(
                url,
                data=body.encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {token}",
                },
                timeout=10,
                verify=self.ssl_verify,
            )
            resp.raise_for_status()
            data = resp.json()
            success = data.get("code") == 0
            return SendResult(
                success=success,
                message="ok" if success else data.get("msg", "unknown error"),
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
