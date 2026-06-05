"""tui 命令：启动 msgbus 统一 TUI"""
from __future__ import annotations

import typer

from msgbus.cli.app import get_storage


def tui_cmd(
    tab: str = typer.Option(
        "channels", "--tab", "-t",
        help="启动时打开的 Tab：channels / history / config",
    ),
) -> None:
    """启动 msgbus TUI（通道 / 历史 / 配置）。"""
    if tab not in ("channels", "history", "config"):
        from rich.console import Console
        Console().print("[red]--tab 只支持 channels / history / config[/red]")
        raise typer.Exit(1)

    storage = get_storage()
    try:
        from msgbus.cli.tui import run_tui
        run_tui(storage, initial_tab=tab)
    finally:
        storage.close()
