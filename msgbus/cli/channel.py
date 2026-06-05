"""channel 子命令：ls / add / del / edit / export"""
from __future__ import annotations

import dataclasses
import json
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from msgbus.cli.app import get_storage
from msgbus.models.channel_config import ChannelConfig
from msgbus.models.channel_type import ChannelType

channel_app = typer.Typer(context_settings={"help_option_names": ["-h", "--help"]}, help="通道管理", no_args_is_help=True)
console = Console()

_SKIP_FIELDS: set[str] = set()

# 按 (channel_type, field_name) 索引的字段可选值
_FIELD_CHOICES: dict[str, dict[str, list[str]]] = {
    "feishu": {"msg_type": ["interactive", "text"]},
    "feishu_app": {
        "msg_type": ["interactive", "text"],
        "receive_id_type": ["user_id", "open_id", "union_id", "email", "chat_id"],
    },
    "wework_robot": {"msg_type": ["text", "markdown"]},
    "dingtalk_group_robot": {"msg_type": ["text", "markdown"]},
    "dingtalk_inner_robot": {"msg_key": ["sampleText", "sampleMarkdown"]},
    "bark": {"level": ["active", "timeSensitive", "passive"]},
    "socket": {
        "method": ["TCP", "UDP", "MQTT"],
        "uri_type": ["tcp", "ssl"],
    },
    "telegram": {
        "method": ["GET", "POST"],
        "parse_mode": ["TEXT", "HTML", "MarkdownV2"],
        "proxy_type": ["http", "socks5"],
    },
    "webhook": {"method": ["GET", "POST", "PUT", "PATCH"]},
}


def _get_channel_fields(channel_type: str) -> list[tuple[str, str, str]]:
    from msgbus.channels import (
        BarkChannel, DingtalkGroupRobotChannel, DingtalkInnerRobotChannel,
        EmailChannel, FeishuChannel, FeishuAppChannel, GotifyChannel,
        SocketChannel, TelegramChannel, UrlSchemeChannel, WebhookChannel,
        WeworkAgentChannel, WeworkRobotChannel,
    )
    cls_map = {
        "feishu": FeishuChannel, "feishu_app": FeishuAppChannel,
        "wework_robot": WeworkRobotChannel, "wework_agent": WeworkAgentChannel,
        "dingtalk_group_robot": DingtalkGroupRobotChannel, "dingtalk_inner_robot": DingtalkInnerRobotChannel,
        "webhook": WebhookChannel, "url_scheme": UrlSchemeChannel,
        "email": EmailChannel, "bark": BarkChannel, "gotify": GotifyChannel, "socket": SocketChannel,
        "telegram": TelegramChannel,
    }
    cls = cls_map.get(channel_type)
    if not cls:
        return []
    result = []
    for f in dataclasses.fields(cls):
        if f.name in _SKIP_FIELDS or not f.init:
            continue
        default = f.default if f.default is not dataclasses.MISSING else ""
        result.append((f.name, str(f.type), str(default)))
    return result


def _guided_prompt(channel_type: str, existing: Optional[dict] = None) -> dict:
    fields = _get_channel_fields(channel_type)
    choices_map = _FIELD_CHOICES.get(channel_type, {})
    config = {}
    for name, type_str, default in fields:
        current = existing.get(name, default) if existing else default
        hint = f"  (当前: {current})" if current else ""
        choices = choices_map.get(name)
        if choices:
            choices_str = ", ".join(choices)
            hint = f"  (可选值: {choices_str}){'，当前: ' + current if current else ''}"
        label = f"{name}{hint}"
        value = typer.prompt(label, default="", show_default=False)
        if not value and current:
            value = str(current)
        if value:
            if choices and value not in choices:
                console.print(f"[red]'{value}' 不是有效值，可选: {', '.join(choices)}[/red]")
                value = typer.prompt(f"请重新输入 {name}", default=current, show_default=True)
                if value not in choices:
                    console.print(f"[yellow]仍使用原值: {current}[/yellow]")
                    value = str(current)
            if "int" in type_str.lower():
                try:
                    value = int(value)
                except ValueError:
                    value = 0
            elif "bool" in type_str.lower():
                value = value.lower() in ("true", "1", "yes")
            elif "dict" in type_str.lower():
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    value = {}
            config[name] = value
    return config


@channel_app.command("ls")
def channel_ls(
    page: int = typer.Option(1, "--page", "-p", help="页码"),
    page_size: int = typer.Option(20, "--page-size", "-s", help="每页条数"),
) -> None:
    """查看所有已保存的通道。"""
    page_size = min(page_size, 20)
    storage = get_storage()
    channels = storage.list_channels()
    storage.close()
    if not channels:
        console.print("[yellow]暂无已保存的通道[/yellow]")
        return

    total = len(channels)
    total_pages = max(1, (total + page_size - 1) // page_size)
    if page > total_pages:
        page = total_pages
    start = (page - 1) * page_size
    end = start + page_size
    page_channels = channels[start:end]

    table = Table(title=f"已保存的通道 (第 {page}/{total_pages} 页，共 {total} 个)", show_header=True, header_style="bold cyan")
    table.add_column("名称", style="green")
    table.add_column("类型", style="cyan")
    table.add_column("创建时间")
    table.add_column("更新时间")
    for ch in page_channels:
        table.add_row(ch.name, ch.type, ch.created_at, ch.updated_at)
    console.print(table)


@channel_app.command("add")
def channel_add(
    name: Optional[str] = typer.Argument(None, help="通道名称"),
    json_data: Optional[str] = typer.Option(None, "--json", "-j", help="JSON 格式配置"),
) -> None:
    """添加通道。"""
    storage = get_storage()

    if json_data:
        data = json.loads(json_data)
        ch_name = data.pop("name", name)
        ch_type = data.pop("type", "")
        if not ch_name:
            console.print("[red]必须指定通道名称[/red]")
            raise typer.Exit(1)
        if not ch_type:
            console.print("[red]必须指定通道类型[/red]")
            raise typer.Exit(1)
        config = ChannelConfig(name=ch_name, type=ch_type, config=data)
    else:
        if not name:
            name = typer.prompt("通道名称")
        if storage.get_channel(name):
            console.print(f"[red]通道 '{name}' 已存在[/red]")
            raise typer.Exit(1)

        console.print("[bold]可用通道类型:[/bold]")
        for ct in ChannelType:
            console.print(f"  {ct.value}")
        ch_type = typer.prompt("通道类型")

        if ch_type not in {ct.value for ct in ChannelType}:
            console.print(f"[red]未知通道类型: {ch_type}[/red]")
            raise typer.Exit(1)

        console.print(f"\n[bold]配置通道 '{name}' ({ch_type})[/bold]")
        console.print("[dim]直接回车使用默认值[/dim]\n")
        config_data = _guided_prompt(ch_type)
        config = ChannelConfig(name=name, type=ch_type, config=config_data)

    storage.save_channel(config.name, config)
    storage.close()
    console.print(f"[green]✓ 通道 '{config.name}' 已保存[/green]")


@channel_app.command("del")
def channel_del(names: list[str] = typer.Argument(..., help="要删除的通道名称（支持多个）")) -> None:
    """删除通道。"""
    storage = get_storage()
    deleted = storage.delete_channels(names)
    storage.close()
    if deleted > 0:
        console.print(f"[green]✓ 已删除 {deleted} 个通道[/green]")
    else:
        console.print("[yellow]未找到匹配的通道[/yellow]")


@channel_app.command("edit")
def channel_edit(
    name: str = typer.Argument(help="通道名称"),
    json_data: Optional[str] = typer.Option(None, "--json", "-j", help="JSON 格式配置"),
) -> None:
    """编辑通道。"""
    storage = get_storage()
    existing = storage.get_channel(name)
    if not existing:
        console.print(f"[red]通道 '{name}' 不存在[/red]")
        raise typer.Exit(1)

    if json_data:
        data = json.loads(json_data)
        data.pop("name", None)
        data.pop("type", None)
        existing.config.update(data)
        storage.save_channel(name, existing)
        storage.close()
        console.print(f"[green]✓ 通道 '{name}' 已更新[/green]")
        return

    console.print(f"[bold]编辑通道 '{name}' ({existing.type})[/bold]")
    console.print("[dim]直接回车保持原值[/dim]\n")
    new_config = _guided_prompt(existing.type, existing.config)
    existing.config.update(new_config)
    storage.save_channel(name, existing)
    storage.close()
    console.print(f"[green]✓ 通道 '{name}' 已更新[/green]")


@channel_app.command("export")
def channel_export(names: list[str] = typer.Argument(..., help="要导出的通道名称")) -> None:
    """导出通道配置为 JSON。"""
    storage = get_storage()
    result = {}
    for name in names:
        ch = storage.get_channel(name)
        if not ch:
            console.print(f"[yellow]通道 '{name}' 不存在，跳过[/yellow]")
            continue
        result[name] = {
            "type": ch.type,
            **ch.config,
        }
    storage.close()
    if result:
        output = json.dumps(result, ensure_ascii=False, indent=2)
        console.print(output)
    else:
        console.print("[yellow]未找到匹配的通道[/yellow]")
