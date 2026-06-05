"""企业微信消息通道：群机器人 + 企业应用"""
from __future__ import annotations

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


# ────────────────────────────────────────────
# 企业微信群机器人
# ────────────────────────────────────────────

@dataclass
class WeworkRobotChannel(BaseChannel):
    """企业微信群 Webhook 机器人。

    配置：
        webhook:   Webhook 地址（必填）
        msg_type:  text | markdown，默认 text
        at_all:    是否 @all
        at_user_ids:    @ 的用户 ID 列表（逗号分隔）
        at_mobiles:     @ 的手机号列表（逗号分隔）
        title_template:  标题模板（可选，支持 {{MSG_TITLE}} 等占位符）
        content_template: 内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
    """

    CHANNEL_NAME: ClassVar[str] = "wework_robot"

    webhook: str = ""
    msg_type: str = "text"
    at_all: bool = False
    at_user_ids: str = ""
    at_mobiles: str = ""
    title_template: str = ""
    content_template: str = ""

    def send(self, message: Message) -> SendResult:
        content = message.render(self.content_template) if self.content_template else message.content
        payload: dict[str, Any] = {}

        if self.msg_type == "markdown":
            payload["msgtype"] = "markdown"
            payload["markdown"] = {"content": content}
        else:
            payload["msgtype"] = "text"
            text_map: dict[str, Any] = {"content": content}
            if self.at_all:
                text_map["mentioned_list"] = ["@all"]
            else:
                if self.at_user_ids:
                    text_map["mentioned_list"] = [s.strip() for s in self.at_user_ids.split(",") if s.strip()]
                if self.at_mobiles:
                    text_map["mentioned_mobile_list"] = [s.strip() for s in self.at_mobiles.split(",") if s.strip()]
            payload["text"] = text_map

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
            success = data.get("errcode") == 0
            return SendResult(
                success=success,
                message="ok" if success else data.get("errmsg", "unknown error"),
                raw_response=resp.text,
                channel_name=self.CHANNEL_NAME,
            )
        except Exception as exc:
            logger.exception("[%s] send failed", self.CHANNEL_NAME)
            return SendResult(success=False, message=self.wrap_error(exc, self.CHANNEL_NAME), channel_name=self.CHANNEL_NAME)


# ────────────────────────────────────────────
# 企业微信企业应用
# ────────────────────────────────────────────

@dataclass
class WeworkAgentChannel(BaseChannel):
    """企业微信企业应用消息推送。

    配置：
        corp_id:     企业 ID（必填）
        agent_id:    应用 agentid（必填）
        secret:      应用 Secret（必填）
        to_user:     接收用户，默认 @all
        to_party:    接收部门
        to_tag:      接收标签
        custom_api:  自定义 API 地址，默认 https://qyapi.weixin.qq.com
        title_template:  标题模板（可选，支持 {{MSG_TITLE}} 等占位符）
        content_template: 内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
    """

    CHANNEL_NAME: ClassVar[str] = "wework_agent"

    corp_id: str = ""
    agent_id: str = ""
    secret: str = ""
    to_user: str = "@all"
    to_party: str = ""
    to_tag: str = ""
    custom_api: str = "https://qyapi.weixin.qq.com"
    title_template: str = ""
    content_template: str = ""

    _access_token: str = field(default="", repr=False, init=False)
    _token_expires: float = field(default=0.0, repr=False, init=False)

    def _get_token(self) -> str:
        if self._access_token and time.time() < self._token_expires:
            return self._access_token

        base = self.custom_api if self.custom_api else "https://qyapi.weixin.qq.com"
        url = f"{base}/cgi-bin/gettoken?corpid={self.corp_id}&corpsecret={self.secret}"
        resp = requests.get(url, timeout=10, verify=self.ssl_verify)
        resp.raise_for_status()
        data = resp.json()
        token = data.get("access_token", "")
        expires = data.get("expires_in", 7200)
        self._access_token = token
        self._token_expires = time.time() + expires - 120
        return token

    def send(self, message: Message) -> SendResult:
        try:
            token = self._get_token()
        except Exception as exc:
            return SendResult(success=False, message=f"get token failed: {exc}", channel_name=self.CHANNEL_NAME)

        base = self.custom_api if self.custom_api else "https://qyapi.weixin.qq.com"
        url = f"{base}/cgi-bin/message/send?access_token={token}"

        content = message.render(self.content_template) if self.content_template else message.content

        payload = {
            "touser": self.to_user,
            "toparty": self.to_party,
            "totag": self.to_tag,
            "msgtype": "text",
            "agentid": self.agent_id,
            "text": {"content": content},
        }
        body = json.dumps(payload, ensure_ascii=False)
        self._log_send(url, body)

        try:
            resp = requests.post(
                url,
                data=body.encode("utf-8"),
                headers={"Content-Type": "application/json"},
                timeout=10,
                verify=self.ssl_verify,
            )
            resp.raise_for_status()
            data = resp.json()
            success = data.get("errcode") == 0
            return SendResult(
                success=success,
                message="ok" if success else data.get("errmsg", "unknown error"),
                raw_response=resp.text,
                channel_name=self.CHANNEL_NAME,
            )
        except Exception as exc:
            logger.exception("[%s] send failed", self.CHANNEL_NAME)
            return SendResult(success=False, message=self.wrap_error(exc, self.CHANNEL_NAME), channel_name=self.CHANNEL_NAME)
