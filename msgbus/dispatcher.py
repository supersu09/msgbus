"""消息调度器：统一入口，根据通道类型路由到对应实现"""
from __future__ import annotations

import dataclasses
import json
import logging
from typing import Any, Optional, Type

from msgbus.channels.base import BaseChannel
from msgbus.channels.feishu import FeishuChannel, FeishuAppChannel
from msgbus.channels.wework import WeworkRobotChannel, WeworkAgentChannel
from msgbus.channels.dingtalk import DingtalkGroupRobotChannel, DingtalkInnerRobotChannel
from msgbus.channels.webhook import WebhookChannel
from msgbus.channels.url_scheme import UrlSchemeChannel
from msgbus.channels.email import EmailChannel
from msgbus.channels.bark import BarkChannel
from msgbus.channels.gotify import GotifyChannel
from msgbus.channels.socket import SocketChannel
from msgbus.channels.telegram import TelegramChannel
from msgbus.models.channel_type import ChannelType
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)

_CHANNEL_MAP: dict[ChannelType, Type[BaseChannel]] = {
    ChannelType.FEISHU: FeishuChannel,
    ChannelType.FEISHU_APP: FeishuAppChannel,
    ChannelType.WEWORK_ROBOT: WeworkRobotChannel,
    ChannelType.WEWORK_AGENT: WeworkAgentChannel,
    ChannelType.DINGTALK_GROUP_ROBOT: DingtalkGroupRobotChannel,
    ChannelType.DINGTALK_INNER_ROBOT: DingtalkInnerRobotChannel,
    ChannelType.WEBHOOK: WebhookChannel,
    ChannelType.URL_SCHEME: UrlSchemeChannel,
    ChannelType.EMAIL: EmailChannel,
    ChannelType.BARK: BarkChannel,
    ChannelType.GOTIFY: GotifyChannel,
    ChannelType.SOCKET: SocketChannel,
    ChannelType.TELEGRAM: TelegramChannel,
}

_ALIAS_MAP: dict[str, ChannelType] = {
    "feishu": ChannelType.FEISHU,
    "飞书": ChannelType.FEISHU,
    "feishu_app": ChannelType.FEISHU_APP,
    "飞书应用": ChannelType.FEISHU_APP,
    "wework_robot": ChannelType.WEWORK_ROBOT,
    "企业微信机器人": ChannelType.WEWORK_ROBOT,
    "wework_agent": ChannelType.WEWORK_AGENT,
    "企业微信应用": ChannelType.WEWORK_AGENT,
    "dingtalk_group_robot": ChannelType.DINGTALK_GROUP_ROBOT,
    "钉钉群机器人": ChannelType.DINGTALK_GROUP_ROBOT,
    "dingtalk_inner_robot": ChannelType.DINGTALK_INNER_ROBOT,
    "钉钉企业机器人": ChannelType.DINGTALK_INNER_ROBOT,
    "webhook": ChannelType.WEBHOOK,
    "url_scheme": ChannelType.URL_SCHEME,
    "email": ChannelType.EMAIL,
    "邮箱": ChannelType.EMAIL,
    "邮件": ChannelType.EMAIL,
    "bark": ChannelType.BARK,
    "gotify": ChannelType.GOTIFY,
    "socket": ChannelType.SOCKET,
    "telegram": ChannelType.TELEGRAM,
}


class MsgBus:
    """多通道消息总线。"""

    def __init__(self) -> None:
        self._channels: dict[str, BaseChannel] = {}

    def register(self, name: str, channel: BaseChannel) -> None:
        self._channels[name] = channel

    def register_config(self, name: str, channel_type: str, config: dict[str, Any]) -> BaseChannel:
        """按类型+配置创建实例并注册，返回创建的通道。公开 API，替代外部访问 _create_channel/_channels。"""
        channel = self._create_channel(channel_type, config)
        self._channels[name] = channel
        return channel

    def has(self, name: str) -> bool:
        """通道是否已注册。"""
        return name in self._channels

    def _create_channel(self, channel_type: str, config: dict[str, Any]) -> BaseChannel:
        """根据类型和配置创建通道实例。"""
        ct = self._resolve_type(channel_type)
        if ct is None:
            raise ValueError(f"unknown channel type: {channel_type}")
        channel_cls = _CHANNEL_MAP.get(ct)
        if channel_cls is None:
            raise ValueError(f"unsupported channel type: {ct}")
        valid_fields = {f.name for f in dataclasses.fields(channel_cls) if f.init}
        filtered = {k: v for k, v in config.items() if k in valid_fields}
        return channel_cls(**filtered)

    def send(self, channel_type: str, config: dict[str, Any], message: Message) -> SendResult:
        ct = self._resolve_type(channel_type)
        if ct is None:
            return SendResult(success=False, message=f"unknown channel type: {channel_type}")
        channel_cls = _CHANNEL_MAP.get(ct)
        if channel_cls is None:
            return SendResult(success=False, message=f"unsupported channel type: {ct}")
        valid_fields = {f.name for f in dataclasses.fields(channel_cls) if f.init}
        filtered = {k: v for k, v in config.items() if k in valid_fields}
        channel = channel_cls(**filtered)
        return channel.send(message)

    def send_to(self, name: str, message: Message) -> SendResult:
        channel = self._channels.get(name)
        if channel is None:
            return SendResult(success=False, message=f"channel not registered: {name}")
        return channel.send(message)

    def send_all(self, message: Message) -> list[SendResult]:
        return [ch.send(message) for ch in self._channels.values()]

    @staticmethod
    def _resolve_type(name: str) -> Optional[ChannelType]:
        if isinstance(name, ChannelType):
            return name
        name_lower = name.lower().strip()
        if name_lower in _ALIAS_MAP:
            return _ALIAS_MAP[name_lower]
        try:
            return ChannelType(name_lower)
        except ValueError:
            return None

    @staticmethod
    def available_channels() -> list[str]:
        return [ct.value for ct in ChannelType]

    @staticmethod
    def load_config(path: str) -> "MsgBus":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        bus = MsgBus()
        for name, cfg in data.get("channels", {}).items():
            ct = cfg.pop("type", None)
            if not ct:
                logger.warning("channel '%s' has no type, skipping", name)
                continue
            channel_type = MsgBus._resolve_type(ct)
            if channel_type is None:
                logger.warning("channel '%s' has unknown type '%s', skipping", name, ct)
                continue
            channel_cls = _CHANNEL_MAP.get(channel_type)
            if channel_cls is None:
                continue
            valid_fields = {f.name for f in dataclasses.fields(channel_cls) if f.init}
            filtered = {k: v for k, v in cfg.items() if k in valid_fields}
            bus.register(name, channel_cls(**filtered))
        return bus
