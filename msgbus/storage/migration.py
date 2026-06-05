"""存储后端迁移：file ↔ sqlite"""
from __future__ import annotations

import logging

from msgbus.storage.base import Storage

logger = logging.getLogger(__name__)


def migrate(src: Storage, dst: Storage) -> int:
    """全量迁移数据从 src 到 dst，返回迁移的记录数。"""
    count = 0

    channels = src.list_channels()
    for ch in channels:
        dst.save_channel(ch.name, ch)
        count += 1
    logger.info("迁移 %d 个通道", len(channels))

    page = 1
    history_count = 0
    while True:
        records, total = src.query_history(page=page, page_size=100)
        if not records:
            break
        for rec in records:
            dst.save_history(rec)
            history_count += 1
        page += 1
        if (page - 1) * 100 >= total:
            break
    logger.info("迁移 %d 条历史记录", history_count)
    count += history_count
    return count
