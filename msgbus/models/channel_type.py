"""通道类型枚举"""
from __future__ import annotations

from enum import Enum


class ChannelType(str, Enum):
    """消息通道类型。"""

    FEISHU = "feishu"
    FEISHU_APP = "feishu_app"
    WEWORK_ROBOT = "wework_robot"
    WEWORK_AGENT = "wework_agent"
    DINGTALK_GROUP_ROBOT = "dingtalk_group_robot"
    DINGTALK_INNER_ROBOT = "dingtalk_inner_robot"
    WEBHOOK = "webhook"
    URL_SCHEME = "url_scheme"
    EMAIL = "email"

    BARK = "bark"
    GOTIFY = "gotify"
    SOCKET = "socket"
    TELEGRAM = "telegram"

