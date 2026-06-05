"""tutorial 子命令：ls / show"""
from __future__ import annotations

import dataclasses

import typer
from rich.console import Console
from rich.table import Table

from msgbus.channels import (
    BarkChannel, DingtalkGroupRobotChannel, DingtalkInnerRobotChannel,
    EmailChannel, FeishuChannel, FeishuAppChannel, GotifyChannel,
    SocketChannel, TelegramChannel, UrlSchemeChannel, WebhookChannel,
    WeworkAgentChannel, WeworkRobotChannel,
)
from msgbus.models.channel_type import ChannelType

tutorial_app = typer.Typer(context_settings={"help_option_names": ["-h", "--help"]}, help="查看通道类型说明", no_args_is_help=True)
console = Console()

_CHANNEL_CLASSES = {
    "feishu": FeishuChannel,
    "feishu_app": FeishuAppChannel,
    "wework_robot": WeworkRobotChannel,
    "wework_agent": WeworkAgentChannel,
    "dingtalk_group_robot": DingtalkGroupRobotChannel,
    "dingtalk_inner_robot": DingtalkInnerRobotChannel,
    "webhook": WebhookChannel,
    "url_scheme": UrlSchemeChannel,
    "email": EmailChannel,
    "bark": BarkChannel,
    "gotify": GotifyChannel,
    "socket": SocketChannel,
    "telegram": TelegramChannel,
}

_CHANNEL_LABELS = {
    "feishu": "飞书 Webhook 机器人",
    "feishu_app": "飞书企业应用",
    "wework_robot": "企业微信群机器人",
    "wework_agent": "企业微信企业应用",
    "dingtalk_group_robot": "钉钉群机器人",
    "dingtalk_inner_robot": "钉钉企业机器人",
    "webhook": "通用 Webhook",
    "url_scheme": "URL Scheme",
    "email": "电子邮件",
    "bark": "Bark 推送",
    "gotify": "Gotify 推送",
    "socket": "Socket (TCP/UDP/MQTT)",
    "telegram": "Telegram Bot",
}

_EXAMPLES = {
    "feishu": {
        "config": {"webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/xxx", "secret": "your-secret", "msg_type": "text"},
        "cli": 'msgbus send my_feishu -t "告警" -m "CPU 超过 90%" -f "monitor"',
    },
    "email": {
        "config": {"from_email": "sender@qq.com", "password": "授权码", "to_emails": "receiver@example.com"},
        "cli": 'msgbus send my_email -t "测试" -m "邮件内容" -f "system"',
    },
    "bark": {
        "config": {"server": "https://api.day.app/your-key"},
        "cli": 'msgbus send my_bark -t "通知" -m "你有新消息" -f "app"',
    },
    "gotify": {
        "config": {"server": "https://gotify.example.com/message?token=xxx", "priority": "5"},
        "cli": 'msgbus send my_gotify -t "告警" -m "磁盘不足" -f "server"',
    },
    "webhook": {
        "config": {"url": "https://hooks.example.com/xxx", "method": "POST"},
        "cli": 'msgbus send my_webhook -t "事件" -m "触发成功" -f "service"',
    },
    "socket": {
        "config": {"method": "MQTT", "address": "broker.example.com", "port": 1883, "out_message_topic": "msgbus/notify"},
        "cli": 'msgbus send my_socket -t "消息" -m "hello" -f "device"',
    },
    "telegram": {
        "config": {"api_token": "123456:ABC-DEF", "chat_id": "123456789", "parse_mode": "HTML"},
        "cli": 'msgbus send my_telegram -t "通知" -m "hello world" -f "bot"',
    },
}


@tutorial_app.command("ls")
def tutorial_ls() -> None:
    """列出所有可用的通道类型。"""
    table = Table(title="可用通道类型", show_header=True, header_style="bold cyan")
    table.add_column("类型标识", style="green")
    table.add_column("说明", style="white")

    for ct in ChannelType:
        label = _CHANNEL_LABELS.get(ct.value, ct.value)
        table.add_row(ct.value, label)

    console.print(table)


@tutorial_app.command("show")
def tutorial_show(channel_type: str = typer.Argument(help="通道类型标识")) -> None:
    """查看通道配置文档和示例。"""
    channel_type = channel_type.lower().strip()
    cls = _CHANNEL_CLASSES.get(channel_type)
    if not cls:
        console.print(f"[red]未知通道类型: {channel_type}[/red]")
        console.print("使用 [bold]msgbus tutorial ls[/bold] 查看所有可用类型")
        raise typer.Exit(1)

    label = _CHANNEL_LABELS.get(channel_type, channel_type)
    console.print(f"\n[bold cyan]{label} ({channel_type})[/bold cyan]\n")

    fields = dataclasses.fields(cls)
    skip = {"CHANNEL_NAME"}

    table = Table(title="配置参数", show_header=True, header_style="bold cyan")
    table.add_column("参数", style="green")
    table.add_column("类型")
    table.add_column("默认值")
    table.add_column("说明")

    for f in fields:
        if f.name in skip or not f.init:
            continue
        default = f.default if f.default is not dataclasses.MISSING else (f.default_factory.__name__ if callable(getattr(f, 'default_factory', None)) else "")
        if isinstance(default, str) and len(default) > 30:
            default = default[:30] + "..."
        table.add_row(f.name, getattr(f, 'type', 'str'), str(default), f.name)

    console.print(table)

    example = _EXAMPLES.get(channel_type)
    if example:
        console.print("\n[bold]配置示例 JSON:[/bold]")
        import json
        console.print(json.dumps(example["config"], ensure_ascii=False, indent=2))
        console.print("\n[bold]CLI 用法:[/bold]")
        console.print(f"  {example['cli']}")
    console.print()
