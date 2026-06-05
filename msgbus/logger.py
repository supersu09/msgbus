"""日志系统

按天轮转，单文件最大 100MB，默认保留 7 天。
日志路径：~/.suscli/msgbus/logs/msgbus.YYYY-MM-DD.log
"""
from __future__ import annotations

import glob
import logging
import os
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler

logger = logging.getLogger("msgbus")

_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class DailySizeRotatingHandler(RotatingFileHandler):
    """按天轮转 + 按大小轮转的 Handler。"""

    def __init__(self, log_dir: str, max_bytes: int = 100 * 1024 * 1024, backup_count: int = 7, encoding: str = "utf-8") -> None:
        self._log_dir = log_dir
        self._current_date = datetime.now().strftime("%Y-%m-%d")
        os.makedirs(log_dir, exist_ok=True)
        filename = os.path.join(log_dir, f"msgbus.{self._current_date}.log")
        super().__init__(filename, maxBytes=max_bytes, backupCount=backup_count, encoding=encoding)

    def shouldRollover(self, record: logging.LogRecord) -> int:
        today = datetime.now().strftime("%Y-%m-%d")
        if today != self._current_date:
            self._current_date = today
            self.baseFilename = os.path.join(self._log_dir, f"msgbus.{today}.log")
            return 1
        return super().shouldRollover(record)

    def doRollover(self) -> None:
        if self.stream:
            self.stream.close()
            self.stream = None
        if os.path.exists(self.baseFilename):
            suffix = f".{int(time.time())}"
            backup = self.baseFilename + suffix
            os.rename(self.baseFilename, backup)
        self.stream = self._open()
        self._cleanup_old_logs()

    def _cleanup_old_logs(self) -> None:
        pattern = os.path.join(self._log_dir, "msgbus.*.log*")
        files = sorted(glob.glob(pattern))
        while len(files) > self.backupCount:
            os.remove(files.pop(0))


def setup_logging(log_dir: str, level: str = "INFO", max_file_size_mb: int = 100, retain_days: int = 7) -> None:
    """初始化日志系统。"""
    root = logging.getLogger("msgbus")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    if root.handlers:
        for h in root.handlers[:]:
            root.removeHandler(h)

    handler = DailySizeRotatingHandler(
        log_dir=log_dir,
        max_bytes=max_file_size_mb * 1024 * 1024,
        backup_count=retain_days,
    )
    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)
    handler.setFormatter(formatter)
    root.addHandler(handler)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.setLevel(logging.WARNING)
    root.addHandler(console)
