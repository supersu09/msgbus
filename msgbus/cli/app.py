"""msgbus CLI 主入口"""
from __future__ import annotations

import json
import os

import typer

from msgbus.logger import setup_logging

app = typer.Typer(context_settings={"help_option_names": ["-h", "--help"]}, 
    name="msgbus",
    help="多通道消息发送工具",
    no_args_is_help=True,
)

CONFIG_DIR = os.path.expanduser("~/.suscli/msgbus")
LOG_DIR = os.path.join(CONFIG_DIR, "logs")

_DEFAULT_CONFIG = {
    "storage": {
        "backend": "file",
        "db_path": "msgbus.db",
        "channels_file": "channels.json",
        "history_file": "history.json",
    },
    "log": {
        "level": "INFO",
        "retain_days": 7,
        "max_file_size_mb": 100,
    },
}


def ensure_config_dir() -> str:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    config_path = os.path.join(CONFIG_DIR, "config.json")
    if not os.path.exists(config_path):
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(_DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
    return CONFIG_DIR


def load_config() -> dict:
    ensure_config_dir()
    config_path = os.path.join(CONFIG_DIR, "config.json")
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    return {**_DEFAULT_CONFIG, **cfg}


def save_config(cfg: dict) -> None:
    ensure_config_dir()
    config_path = os.path.join(CONFIG_DIR, "config.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def init_logging() -> None:
    cfg = load_config()
    log_cfg = cfg.get("log", {})
    setup_logging(
        log_dir=LOG_DIR,
        level=log_cfg.get("level", "INFO"),
        max_file_size_mb=log_cfg.get("max_file_size_mb", 100),
        retain_days=log_cfg.get("retain_days", 7),
    )


def get_storage():
    from msgbus.storage.file import FileStorage
    from msgbus.storage.sqlite import SqliteStorage

    cfg = load_config()
    storage_cfg = cfg.get("storage", {})
    backend = storage_cfg.get("backend", "file")

    if backend == "sqlite":
        db_path = os.path.join(CONFIG_DIR, storage_cfg.get("db_path", "msgbus.db"))
        return SqliteStorage(db_path)
    else:
        return FileStorage(CONFIG_DIR)


# 注册子命令
from msgbus.cli.tutorial import tutorial_app  # noqa: E402
from msgbus.cli.channel import channel_app  # noqa: E402
from msgbus.cli.send_cmd import send  # noqa: E402
from msgbus.cli.history import history_cmd  # noqa: E402
from msgbus.cli.tui_cmd import tui_cmd  # noqa: E402
from msgbus.cli.config import config_app  # noqa: E402

app.add_typer(tutorial_app, name="tutorial")
app.add_typer(channel_app, name="channel")
app.add_typer(config_app, name="config")
app.command("send")(send)
app.command("history")(history_cmd)
app.command("tui")(tui_cmd)


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    init_logging()


def cli_main() -> None:
    app()
