"""消息数据模型"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Message:
    """统一的待发送消息体。

    每个通道从 Message 中提取自己需要的字段，忽略不需要的。
    """

    title: str = ""
    content: str = ""
    from_: str = ""
    date: datetime = field(default_factory=datetime.now)

    def render(self, template: str) -> str:
        """用消息字段渲染模板字符串。"""
        now_str = self.date.strftime("%Y-%m-%d %H:%M:%S")
        return (
            template.replace("{{MSG_TITLE}}", self.title)
            .replace("{{MSG_CONTENT}}", self.content)
            .replace("{{MSG_FROM}}", self.from_)
            .replace("{{MSG_TIME}}", now_str)
        )
