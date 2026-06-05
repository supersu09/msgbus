"""config 子命令：set / show"""
from __future__ import annotations

import json

import typer
from rich.console import Console

from msgbus.cli.app import CONFIG_DIR, load_config, save_config

config_app = typer.Typer(context_settings={"help_option_names": ["-h", "--help"]}, help="配置管理", no_args_is_help=True)
console = Console()


@config_app.command("set")
def config_set(key_value: str = typer.Argument(help="配置项，格式: key=value（如 storage=sqlite 或 log.level=DEBUG）")) -> None:
    """设置配置项。"""
    cfg = load_config()

    if "=" not in key_value:
        console.print("[red]格式错误，请使用 key=value[/red]")
        raise typer.Exit(1)

    key, value = key_value.split("=", 1)

    if key == "storage":
        if value not in ("file", "sqlite"):
            console.print("[red]storage 只支持 file 或 sqlite[/red]")
            raise typer.Exit(1)

        old_backend = cfg.get("storage", {}).get("backend", "file")
        if old_backend == value:
            console.print(f"[yellow]当前已是 {value} 模式[/yellow]")
            return

        cfg.setdefault("storage", {})["backend"] = value
        save_config(cfg)

        from msgbus.storage.file import FileStorage
        from msgbus.storage.sqlite import SqliteStorage
        from msgbus.storage.migration import migrate

        if value == "sqlite":
            src = FileStorage(CONFIG_DIR)
            dst = SqliteStorage(f"{CONFIG_DIR}/msgbus.db")
        else:
            src = SqliteStorage(f"{CONFIG_DIR}/msgbus.db")
            dst = FileStorage(CONFIG_DIR)

        try:
            count = migrate(src, dst)
            console.print(f"[green]✓ 已切换为 {value} 模式，迁移了 {count} 条记录[/green]")
        except Exception as exc:
            cfg["storage"]["backend"] = old_backend
            save_config(cfg)
            console.print(f"[red]迁移失败: {exc}[/red]")
            raise typer.Exit(1)
        finally:
            src.close()
            dst.close()

    elif key == "log.level":
        if value.upper() not in ("DEBUG", "INFO", "WARNING", "ERROR"):
            console.print("[red]日志级别只支持 DEBUG/INFO/WARNING/ERROR[/red]")
            raise typer.Exit(1)
        cfg.setdefault("log", {})["level"] = value.upper()
        save_config(cfg)
        console.print(f"[green]✓ 日志级别已设为 {value.upper()}[/green]")

    elif key == "log.retain_days":
        try:
            days = int(value)
        except ValueError:
            console.print("[red]保留天数必须是整数[/red]")
            raise typer.Exit(1)
        cfg.setdefault("log", {})["retain_days"] = days
        save_config(cfg)
        console.print(f"[green]✓ 日志保留天数已设为 {days}[/green]")

    elif key == "log.max_file_size_mb":
        try:
            size = int(value)
        except ValueError:
            console.print("[red]文件大小必须是整数（MB）[/red]")
            raise typer.Exit(1)
        cfg.setdefault("log", {})["max_file_size_mb"] = size
        save_config(cfg)
        console.print(f"[green]✓ 日志文件最大大小已设为 {size}MB[/green]")

    else:
        console.print(f"[red]未知配置项: {key}[/red]")
        console.print("[dim]可用配置: storage, log.level, log.retain_days, log.max_file_size_mb[/dim]")
        raise typer.Exit(1)



@config_app.command("ls")
def config_ls() -> None:
    """列出所有可用的配置项。"""
    from rich.table import Table

    cfg = load_config()

    items = [
        ("storage.backend", "file / sqlite", "存储后端"),
        ("storage.db_path", "文件路径", "SQLite 数据库文件名"),
        ("storage.channels_file", "文件路径", "通道配置文件名"),
        ("storage.history_file", "文件路径", "历史记录文件名"),
        ("log.level", "DEBUG / INFO / WARNING / ERROR", "日志级别"),
        ("log.retain_days", "天数", "日志保留天数"),
        ("log.max_file_size_mb", "MB", "单个日志文件最大大小"),
    ]

    table = Table(title="可用配置项", show_header=True, header_style="bold cyan")
    table.add_column("配置项", style="green")
    table.add_column("当前值")
    table.add_column("可选值")
    table.add_column("说明")

    for key, options, desc in items:
        parts = key.split(".")
        value = cfg
        for p in parts:
            value = value.get(p, "") if isinstance(value, dict) else ""
        table.add_row(key, str(value), options, desc)

    console.print(table)
    console.print("[dim]使用 msgbus config set key=value 修改配置[/dim]")


@config_app.command("show")
def config_show() -> None:
    """显示当前配置。"""
    cfg = load_config()
    console.print(json.dumps(cfg, ensure_ascii=False, indent=2))
