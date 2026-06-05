"""电子邮件消息通道"""
from __future__ import annotations

import logging
import smtplib
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import ClassVar

from msgbus.channels.base import BaseChannel
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)

# 常见邮箱类型自动映射
_MAIL_PRESETS: dict[str, dict] = {
    "@qq.com": {"host": "smtp.qq.com", "port": 465, "ssl": True},
    "@foxmail.com": {"host": "smtp.qq.com", "port": 465, "ssl": True},
    "@exmail.qq.com": {"host": "smtp.exmail.qq.com", "port": 465, "ssl": True},
    "@gmail.com": {"host": "smtp.gmail.com", "port": 465, "ssl": True},
    "@yeah.net": {"host": "smtp.yeah.net", "port": 465, "ssl": True},
    "@163.com": {"host": "smtp.163.com", "port": 465, "ssl": True},
    "@126.com": {"host": "smtp.126.com", "port": 465, "ssl": True},
    "@sina.com": {"host": "smtp.sina.com", "port": 465, "ssl": True},
    "@sina.cn": {"host": "smtp.sina.cn", "port": 465, "ssl": True},
    "@139.com": {"host": "smtp.139.com", "port": 465, "ssl": True},
    "@189.cn": {"host": "smtp.189.cn", "port": 465, "ssl": True},
    "@icloud.com": {"host": "smtp.mail.me.com", "port": 587, "ssl": False, "start_tls": True},
}


@dataclass
class EmailChannel(BaseChannel):
    """电子邮件通道。

    配置：
        host:         SMTP 服务器地址（必填，或通过 mail_type 自动填充）
        port:         SMTP 端口（必填，或通过 mail_type 自动填充）
        from_email:   发件邮箱（必填）
        password:     邮箱密码 / 授权码（必填）
        to_emails:    收件邮箱列表（逗号分隔，必填）
        nickname:     发件人昵称（可选）
        use_ssl:      是否使用 SSL，默认 True
        start_tls:    是否使用 STARTTLS，默认 False
        title_template: 主题模板（可选）
        content_template: 内容模板（可选，支持 {{MSG_CONTENT}} 等占位符）
    """

    CHANNEL_NAME: ClassVar[str] = "email"

    host: str = ""
    port: int = 465
    from_email: str = ""
    password: str = ""
    to_emails: str = ""
    nickname: str = ""
    use_ssl: bool = True
    start_tls: bool = False
    title_template: str = ""
    content_template: str = ""

    def __post_init__(self) -> None:
        # 自动填充预设邮箱配置
        if not self.host:
            for suffix, preset in _MAIL_PRESETS.items():
                if self.from_email.endswith(suffix):
                    self.host = preset["host"]
                    self.port = preset.get("port", 465)
                    self.use_ssl = preset.get("ssl", True)
                    self.start_tls = preset.get("start_tls", False)
                    break

    def send(self, message: Message) -> SendResult:
        if not self.host:
            return SendResult(success=False, message="SMTP host not configured", channel_name=self.CHANNEL_NAME)

        recipients = [addr.strip() for addr in self.to_emails.split(",") if addr.strip()]
        if not recipients:
            return SendResult(success=False, message="no recipients", channel_name=self.CHANNEL_NAME)

        subject = message.render(self.title_template) if self.title_template else message.title
        body = message.render(self.content_template) if self.content_template else message.content

        msg = MIMEMultipart()
        msg["From"] = f"{self.nickname} <{self.from_email}>" if self.nickname else self.from_email
        msg["To"] = ", ".join(recipients)
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain", "utf-8"))

        try:
            if self.use_ssl:
                smtp = smtplib.SMTP_SSL(self.host, self.port, timeout=30)
            else:
                smtp = smtplib.SMTP(self.host, self.port, timeout=30)
                if self.start_tls:
                    smtp.starttls()

            smtp.login(self.from_email, self.password)
            smtp.sendmail(self.from_email, recipients, msg.as_string())
            smtp.quit()

            return SendResult(
                success=True,
                message="ok",
                channel_name=self.CHANNEL_NAME,
            )
        except Exception as exc:
            logger.exception("[%s] send failed", self.CHANNEL_NAME)
            return SendResult(
                success=False,
                message=self.wrap_error(exc, self.CHANNEL_NAME),
                channel_name=self.CHANNEL_NAME,
            )
