"""钉钉消息通道：群自定义机器人 + 企业内机器人"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, ClassVar

import requests

from msgbus.channels.base import BaseChannel
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)


# ────────────────────────────────────────────
# 钉钉群自定义机器人
# ────────────────────────────────────────────

@dataclass
class DingtalkGroupRobotChannel(BaseChannel):
    """钉钉群自定义机器人。

    配置：
        token:        access_token 或完整 webhook URL
        secret:       签名密钥（可选，启用加签验证时必填）
        msg_type:     text | markdown，默认 text
        title_template: 标题模板（可选，支持 {{MSG_TITLE}} 等占位符）
        content_template: 内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
        at_all:       是否 @all
        at_mobiles:   @ 手机号（逗号/分号分隔）
        at_dingtalk_ids: @ 用户 ID（逗号/分号分隔）
    """

    CHANNEL_NAME: ClassVar[str] = "dingtalk_group_robot"

    token: str = ""
    secret: str = ""
    msg_type: str = "text"
    title_template: str = ""
    content_template: str = ""
    at_all: bool = False
    at_mobiles: str = ""
    at_dingtalk_ids: str = ""

    def send(self, message: Message) -> SendResult:

        content = message.render(self.content_template) if self.content_template else message.content

        # 组装 webhook URL
        url = self.token if self.token.startswith("http") else f"https://oapi.dingtalk.com/robot/send?access_token={self.token}"

        # 加签
        if self.secret:
            ts = int(time.time() * 1000)
            string_to_sign = f"{ts}\n{self.secret}"
            sign_data = hmac.new(
                self.secret.encode("utf-8"),
                string_to_sign.encode("utf-8"),
                hashlib.sha256,
            ).digest()
            sign = urllib.parse.quote_plus(base64.b64encode(sign_data).decode("utf-8"))
            url += f"&timestamp={ts}&sign={sign}"

        # @ 信息
        at_map: dict[str, Any] = {"isAtAll": self.at_all}
        if not self.at_all:
            if self.at_mobiles:
                mobiles = [s.strip() for s in re.split(r"[,，;；]", self.at_mobiles) if s.strip()]
                at_map["atMobiles"] = mobiles
                for m in mobiles:
                    if f"@{m}" not in content:
                        content += f" @{m}"
            if self.at_dingtalk_ids:
                ids = [s.strip() for s in re.split(r"[,，;；]", self.at_dingtalk_ids) if s.strip()]
                at_map["atDingtalkIds"] = ids
                for did in ids:
                    if f"@{did}" not in content:
                        content += f" @{did}"

        payload: dict[str, Any] = {"msgtype": self.msg_type, "at": at_map}

        if self.msg_type == "markdown":
            title = message.render(self.title_template) if self.title_template else message.title
            payload["markdown"] = {"title": title, "text": content}
        else:
            payload["text"] = {"content": content}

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


# ────────────────────────────────────────────
# 钉钉企业内机器人
# ────────────────────────────────────────────

@dataclass
class DingtalkInnerRobotChannel(BaseChannel):
    """钉钉企业内机器人（工作通知）。

    配置：
        app_key:      应用 AppKey（必填）
        app_secret:   应用 AppSecret（必填）
        agent_id:     应用 AgentId（必填）
        user_ids:     接收用户 ID（逗号/分号/竖线分隔）
        msg_key:      sampleText | sampleMarkdown，默认 sampleText
        title_template: 标题模板（可选，支持 {{MSG_TITLE}} 等占位符）
        content_template: 内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
    """

    CHANNEL_NAME: ClassVar[str] = "dingtalk_inner_robot"

    app_key: str = ""
    app_secret: str = ""
    agent_id: str = ""
    user_ids: str = ""
    msg_key: str = "sampleText"
    title_template: str = ""
    content_template: str = ""

    _access_token: str = field(default="", repr=False, init=False)
    _token_expires: float = field(default=0.0, repr=False, init=False)

    def _get_token(self) -> str:
        if self._access_token and time.time() < self._token_expires:
            return self._access_token

        url = "https://api.dingtalk.com/v1.0/oauth2/accessToken"
        payload = json.dumps({"appKey": self.app_key, "appSecret": self.app_secret})
        resp = requests.post(
            url,
            data=payload.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            timeout=10,
            verify=self.ssl_verify,
        )
        resp.raise_for_status()
        data = resp.json()
        token = data.get("accessToken", "")
        expire = data.get("expireIn", 7200)
        self._access_token = token
        self._token_expires = time.time() + expire - 120
        return token

    def send(self, message: Message) -> SendResult:
        try:
            token = self._get_token()
        except Exception as exc:
            return SendResult(success=False, message=f"get token failed: {exc}", channel_name=self.CHANNEL_NAME)


        url = "https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend"

        content = message.render(self.content_template) if self.content_template else message.content

        msg_param: dict[str, Any] = {}
        if self.msg_key == "sampleMarkdown":
            title = message.render(self.title_template) if self.title_template else message.title
            msg_param["title"] = title
            msg_param["text"] = content
        else:
            msg_param["content"] = content

        user_id_list = [s.strip() for s in re.split(r"[,，;；|]", self.user_ids) if s.strip()]

        payload = {
            "robotCode": self.app_key,
            "userIds": user_id_list,
            "msgKey": self.msg_key,
            "msgParam": json.dumps(msg_param, ensure_ascii=False),
        }
        body = json.dumps(payload, ensure_ascii=False)
        self._log_send(url, body)

        try:
            resp = requests.post(
                url,
                data=body.encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-acs-dingtalk-access-token": token,
                },
                timeout=10,
                verify=self.ssl_verify,
            )
            resp.raise_for_status()
            data = resp.json()
            success = bool(data.get("processQueryKey"))
            return SendResult(
                success=success,
                message="ok" if success else resp.text,
                raw_response=resp.text,
                channel_name=self.CHANNEL_NAME,
            )
        except Exception as exc:
            logger.exception("[%s] send failed", self.CHANNEL_NAME)
            return SendResult(success=False, message=self.wrap_error(exc, self.CHANNEL_NAME), channel_name=self.CHANNEL_NAME)
