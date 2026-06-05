"""Fernet 对称加密工具

密钥派生自 hostname + username，用户无感知。
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os
import platform

from cryptography.fernet import Fernet

logger = logging.getLogger(__name__)

_PREFIX = "enc:"


def _derive_key() -> bytes:
    hostname = platform.node() or "unknown"
    username = os.environ.get("USER", os.environ.get("USERNAME", "unknown"))
    raw = f"{hostname}:{username}:msgbus".encode("utf-8")
    digest = hashlib.sha256(raw).digest()
    return base64.urlsafe_b64encode(digest)


def _fernet() -> Fernet:
    return Fernet(_derive_key())


def encrypt_field(plain: str) -> str:
    if not plain:
        return plain
    f = _fernet()
    encrypted = f.encrypt(plain.encode("utf-8"))
    return _PREFIX + encrypted.decode("utf-8")


def decrypt_field(cipher: str) -> str:
    if not cipher or not cipher.startswith(_PREFIX):
        return cipher
    f = _fernet()
    try:
        decrypted = f.decrypt(cipher[len(_PREFIX):].encode("utf-8"))
        return decrypted.decode("utf-8")
    except Exception:
        logger.warning("解密失败，返回原始值")
        return cipher


def is_encrypted(value: str) -> bool:
    return isinstance(value, str) and value.startswith(_PREFIX)


SENSITIVE_KEYS = frozenset({
    "secret", "password", "token", "webhook", "app_secret",
    "from_email", "to_emails", "key",
})


def encrypt_config(config: dict) -> dict:
    result = dict(config)
    for k, v in result.items():
        if k in SENSITIVE_KEYS and isinstance(v, str) and v and not is_encrypted(v):
            result[k] = encrypt_field(v)
    return result


def decrypt_config(config: dict) -> dict:
    result = dict(config)
    for k, v in result.items():
        if isinstance(v, str) and is_encrypted(v):
            result[k] = decrypt_field(v)
    return result
