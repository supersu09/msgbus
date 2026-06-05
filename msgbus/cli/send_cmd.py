"""send 命令"""
from __future__ import annotations

import time
from datetime import datetime
from typing import List

import typer
from rich.console import Console

from msgbus.cli.app import get_storage
from msgbus.dispatcher import MsgBus
from msgbus.models.history import HistoryRecord
from msgbus.models.message import Message

console = Console()


def send(
    names: List[str] = typer.Argument(..., help="目标通道名称（支持多个）"),
    title: str = typer.Option(..., "--title", "-t", help="消息标题（必填）"),
    content: str = typer.Option(..., "--content", "-m", help="消息内容（必填）"),
    from_: str = typer.Option(..., "--from", "-f", help="消息来源（必填）"),
) -> None:
    """向指定通道发送消息。"""
    storage = get_storage()
    bus = MsgBus()

    registered: list[str] = []
    for name in names:
        ch = storage.get_channel(name)
        if not ch:
            console.print(f"[red]✗ 通道 '{name}' 不存在[/red]")
            continue
        bus.register_config(name, ch.type, ch.config)
        registered.append((name, ch.type))

    msg = Message(title=title, content=content, from_=from_, date=datetime.now())

    all_ok = True
    for name, ch_type in registered:
        start = time.monotonic()
        result = bus.send_to(name, msg)
        elapsed = (time.monotonic() - start) * 1000
        result.elapsed_ms = elapsed

        record = HistoryRecord(
            channel_name=name,
            channel_type=ch_type,
            title=title,
            content=content,
            from_=from_,
            success=result.success,
            error_message="" if result.success else result.message,
            elapsed_ms=elapsed,
            raw_response=result.raw_response if not result.success else None,
        )
        storage.save_history(record)

        if result.success:
            console.print(f"[green]✓ [{name}] 发送成功 (耗时 {elapsed:.0f}ms)[/green]")
        else:
            console.print(f"[red]✗ [{name}] 发送失败: {result.message}[/red]")
            all_ok = False

    storage.close()
    if not all_ok:
        raise typer.Exit(1)
