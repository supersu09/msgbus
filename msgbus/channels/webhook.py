"""通用 Webhook 消息通道"""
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
from typing import ClassVar

import requests

from msgbus.channels.base import BaseChannel
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)


def _escape_json_value(s: str) -> str:
    return json.dumps(s)[1:-1]


@dataclass
class WebhookChannel(BaseChannel):
    """通用 Webhook 通道。

    支持 GET / POST / PUT / PATCH，支持 JSON body 和表单 body，
    支持自定义 headers、HmacSHA256 签名、Basic Auth、代理。

    配置：
        url:           请求地址（必填）
        method:        GET | POST | PUT | PATCH，默认 POST
        secret:        HmacSHA256 签名密钥（可选）
        body_template: 请求体模板，支持占位符（可选）
        headers:       自定义 headers（可选）
        response_match: 响应体匹配字符串，用于判断成功（可选）
        timeout:       请求超时秒数，默认 10
        ssl_verify:    是否验证 SSL 证书，默认 True（可选）
    """

    CHANNEL_NAME: ClassVar[str] = "webhook"

    url: str = ""
    method: str = "POST"
    secret: str = ""
    body_template: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    response_match: str = ""
    timeout: int = 10

    def send(self, message: Message) -> SendResult:
        url = self.url
        content = message.content
        from_ = message.from_
        ts = int(time.time() * 1000) if self.secret else 0

        # 计算签名
        sign = ""
        if self.secret:
            ts = int(time.time() * 1000)
            string_to_sign = f"{ts}\n{self.secret}"
            sign_data = hmac.new(
                self.secret.encode("utf-8"),
                string_to_sign.encode("utf-8"),
                hashlib.sha256,
            ).digest()
            sign = urllib.parse.quote_plus(base64.b64encode(sign_data).decode("utf-8"))

        # 解析 Basic Auth（URL 中嵌入 user:pass@host）
        auth_user, auth_pass = "", ""
        basic_auth_re = re.compile(r"^(https?://)([^:]+):([^@]+)@(.+)", re.IGNORECASE)
        m = basic_auth_re.match(url)
        if m:
            url = f"{m.group(1)}{m.group(4)}"
            auth_user, auth_pass = m.group(2), m.group(3)

        # 判断 Content-Type
        ct = self._content_type()
        is_json = "application/json" in ct if ct else True

        req_headers = dict(self.headers)

        if self.method.upper() == "GET":
            # GET 模式：参数拼 URL
            params = {
                "from": from_,
                "content": content,
            }
            if sign:
                params["timestamp"] = str(ts)
                params["sign"] = sign
            sep = "&" if "?" in url else "?"
            url += sep + urllib.parse.urlencode(params)
            self._log_send(url, "GET")
            resp = requests.get(url, headers=req_headers, auth=(auth_user, auth_pass) if auth_user else None, timeout=self.timeout, verify=self.ssl_verify)
        else:
            # POST/PUT/PATCH
            if self.body_template:
                body_str = (
                    self.body_template.replace("[from]", _escape_json_value(from_))
                    .replace("[content]", _escape_json_value(content))
                    .replace("[msg]", _escape_json_value(content))
                    .replace("[org_content]", _escape_json_value(content))
                    .replace("[timestamp]", str(ts))
                    .replace("[sign]", sign)
                )
                if is_json:
                    # 尝试解析为 JSON 重新序列化确保合法
                    try:
                        body_bytes = json.dumps(json.loads(body_str), ensure_ascii=False).encode("utf-8")
                    except json.JSONDecodeError:
                        body_bytes = body_str.encode("utf-8")
                else:
                    body_bytes = body_str.encode("utf-8")
            else:
                # 默认 JSON body
                payload = {"title": message.title, "content": content, "from": from_}
                if sign:
                    payload["timestamp"] = ts
                    payload["sign"] = sign
                body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")

            if "Content-Type" not in {k for k in req_headers} and is_json:
                req_headers["Content-Type"] = "application/json"

            self._log_send(url, body_bytes.decode("utf-8", errors="replace"))
            resp = requests.request(
                self.method.upper(),
                url,
                data=body_bytes,
                headers=req_headers,
                auth=(auth_user, auth_pass) if auth_user else None,
                timeout=self.timeout,
                verify=self.ssl_verify,
            )

        try:
            resp.raise_for_status()
            text = resp.text
            if self.response_match:
                success = self.response_match in text
            else:
                success = resp.status_code < 400
            return SendResult(
                success=success,
                message="ok" if success else f"response not matched: {text[:200]}",
                raw_response=text,
                channel_name=self.CHANNEL_NAME,
            )
        except requests.HTTPError as exc:
            text = resp.text if resp else ""
            if self.response_match and self.response_match in text:
                return SendResult(success=True, message="matched in error response", raw_response=text, channel_name=self.CHANNEL_NAME)
            return SendResult(success=False, message=self.wrap_error(exc, self.CHANNEL_NAME), raw_response=text, channel_name=self.CHANNEL_NAME)
        except Exception as exc:
            logger.exception("[%s] send failed", self.CHANNEL_NAME)
            return SendResult(success=False, message=self.wrap_error(exc, self.CHANNEL_NAME), channel_name=self.CHANNEL_NAME)

    def _content_type(self) -> str:
        for k, v in self.headers.items():
            if k.lower() == "content-type":
                return v
        return ""
