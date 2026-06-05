"""msgbus - 多通道消息发送库

支持飞书、企业微信、钉钉、Webhook、URL Scheme、邮箱等消息通道。
可独立使用，不依赖任何业务系统。
"""

__version__ = "0.2.0"

from msgbus.dispatcher import MsgBus

__all__ = ["MsgBus"]
