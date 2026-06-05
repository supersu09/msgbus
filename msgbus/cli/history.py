"""history 命令：查看发送历史"""
from __future__ import annotations

from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from msgbus.cli.app import get_storage

console = Console()


def history_cmd(
    query: Optional[str] = typer.Option(None, "--query", "-q", help="模糊搜索 title/content/from"),
    type_filter: Optional[str] = typer.Option(None, "--type", help="按状态过滤: success / error"),
    from_filter: Optional[str] = typer.Option(None, "--from", help="按消息来源过滤"),
    page: int = typer.Option(1, "--page", "-p", help="页码"),
    page_size: int = typer.Option(20, "--page-size", "-s", help="每页条数"),
) -> None:
    """查看发送历史。"""
    if type_filter and type_filter not in ("success", "error"):
        console.print("[red]--type 只支持 success 或 error[/red]")
        raise typer.Exit(1)

    storage = get_storage()
    records, total = storage.query_history(
        page=page, page_size=page_size,
        query=query, type_filter=type_filter, from_filter=from_filter,
    )
    storage.close()

    if not records:
        console.print("[yellow]暂无发送记录[/yellow]")
        return

    table = Table(title=f"发送历史 (第 {page} 页, 共 {total} 条)", show_header=True, header_style="bold cyan")
    table.add_column("时间", style="dim")
    table.add_column("通道", style="green")
    table.add_column("标题")
    table.add_column("来源")
    table.add_column("状态")
    table.add_column("耗时")
    for r in records:
        status = "[green]✓[/green]" if r.success else "[red]✗[/red]"
        elapsed = f"{r.elapsed_ms:.0f}ms"
        title_short = r.title[:20] + "..." if len(r.title) > 20 else r.title
        table.add_row(r.created_at, r.channel_name, title_short, r.from_, status, elapsed)
    console.print(table)
    total_pages = (total + page_size - 1) // page_size
    console.print(f"[dim]第 {page}/{total_pages} 页，共 {total} 条记录[/dim]")
