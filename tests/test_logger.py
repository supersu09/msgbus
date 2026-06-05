"""日志系统测试"""
import logging
import os

from msgbus.logger import setup_logging


def test_setup_creates_log_dir(tmp_path):
    log_dir = str(tmp_path / "logs")
    setup_logging(log_dir, level="DEBUG", max_file_size_mb=10, retain_days=3)
    assert os.path.isdir(log_dir)


def test_logging_writes(tmp_path):
    log_dir = str(tmp_path / "logs")
    setup_logging(log_dir, level="DEBUG", max_file_size_mb=10, retain_days=3)
    logger = logging.getLogger("msgbus")
    logger.info("test message")
    import time
    time.sleep(0.1)

    log_files = [f for f in os.listdir(log_dir) if f.endswith(".log")]
    assert len(log_files) >= 1

    with open(os.path.join(log_dir, log_files[0])) as f:
        content = f.read()
    assert "test message" in content
