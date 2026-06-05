"""Bark 推送消息通道"""
from __future__ import annotations

import base64
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, ClassVar

import requests

from msgbus.channels.base import BaseChannel
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)


def _escape_json_value(s: str) -> str:
    return json.dumps(s)[1:-1]


@dataclass
class BarkChannel(BaseChannel):
    """Bark 推送通道。

    通过 Bark 服务向 iOS 设备推送通知。
    支持 AES 加密、Basic Auth、自动复制验证码等。

    配置：
        server:          Bark 服务器地址（必填，如 https://api.day.app/xxxxx）
        group:           分组名称（可选）
        icon:            消息图标 URL（可选）
        sound:           消息提示音（可选）
        badge:           角标数字（可选）
        url:             消息链接模板（可选，支持占位符）
        level:           通知级别：active/timeSensitive/passive，默认 active
        call:            持续提醒（可选，如 "1"）
        title_template:  标题模板（可选）
        content_template: 内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
        auto_copy:       自动复制内容模板（可选）
        transformation:  加密算法（可选，如 AES/CBC/PKCS5Padding）
        key:             加密密钥（可选，需配合 transformation）
        iv:              加密初始向量（可选，留空则自动随机生成）
    """

    CHANNEL_NAME: ClassVar[str] = "bark"

    server: str = ""
    group: str = ""
    icon: str = ""
    sound: str = ""
    badge: str = ""
    url: str = ""
    level: str = "active"
    call: str = ""
    title_template: str = ""
    content_template: str = ""
    auto_copy: str = ""
    transformation: str = ""
    key: str = ""
    iv: str = ""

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

        msg_map: dict[str, Any] = {
            "title": title,
            "body": content,
            "isArchive": 1,
        }
        if self.group:
            msg_map["group"] = self.group
        if self.icon:
            msg_map["icon"] = self.icon
        if self.level:
            msg_map["level"] = self.level
        if self.sound:
            msg_map["sound"] = self.sound
        if self.badge:
            msg_map["badge"] = self.badge
        if self.url:
            msg_map["url"] = message.render(self.url)
        if self.call:
            msg_map["call"] = self.call

        # 自动复制：尝试提取验证码
        if self.auto_copy:
            msg_map["copy"] = message.render(self.auto_copy)
            msg_map["autoCopy"] = 1
        else:
            code = _extract_code(content)
            if code:
                msg_map["copy"] = code
                msg_map["autoCopy"] = 1

        request_msg = json.dumps(msg_map, ensure_ascii=False)
        self._log_send(url, request_msg)

        try:
            # 加密模式
            if self.transformation and self.key:
                encrypted, used_iv = _aes_encrypt(request_msg, self.transformation, self.key, self.iv)
                params = {"ciphertext": encrypted}
                if used_iv:
                    params["iv"] = used_iv
                resp = requests.post(
                    url,
                    data=params,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    auth=auth,
                    timeout=10,
                    verify=self.ssl_verify,
                )
            else:
                resp = requests.post(
                    url,
                    data=request_msg.encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    auth=auth,
                    timeout=10,
                    verify=self.ssl_verify,
                )

            resp.raise_for_status()
            data = resp.json()
            success = data.get("code") == 200
            return SendResult(
                success=success,
                message="ok" if success else data.get("message", "unknown error"),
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


def _extract_code(content: str) -> str:
    """尝试从内容中提取验证码。"""
    import re as _re
    pattern = _re.compile(
        r"(验证码|授权码|校验码|确认码|动态码|安全码|登入码|认证码|识别码|动态密码|动态口令|"
        r"[Cc][Oo][Dd][Ee]|[Vv]erification)\s?[:：\s是为]{0,3}"
        r"[（(【\[{]?(\d{4,7})[）)】\]}]?",
    )
    m = pattern.search(content)
    if m:
        return m.group(2)
    return ""


def _aes_encrypt(plain_text: str, transformation: str, key: str, iv: str) -> tuple[str, str]:
    """AES 加密，返回 (ciphertext_base64, used_iv)。"""
    import os
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives import padding as sym_padding

    # 统一处理 transformation 名称
    algo = transformation.replace("AES128", "AES").replace("AES192", "AES").replace("AES256", "AES")
    used_iv = iv
    if not used_iv:
        used_iv = os.urandom(16).hex()[:16]

    # 确保密钥长度正确（AES 需要 16/24/32 字节）
    key_bytes = key.encode("utf-8")[:32].ljust(32, b"\0")
    iv_bytes = used_iv.encode("utf-8")[:16].ljust(16, b"\0")

    if "CBC" in algo:
        cipher = Cipher(algorithms.AES(key_bytes), modes.CBC(iv_bytes))
    elif "ECB" in algo:
        cipher = Cipher(algorithms.AES(key_bytes), modes.ECB())
    else:
        raise ValueError(f"Unsupported transformation: {transformation}")

    padder = sym_padding.PKCS7(128).padder()
    padded = padder.update(plain_text.encode("utf-8")) + padder.finalize()
    encryptor = cipher.encryptor()
    encrypted = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(encrypted).decode("utf-8"), used_iv
