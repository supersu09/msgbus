"""文件存储测试"""
import json
import os

import pytest
from msgbus.storage.file import FileStorage
from msgbus.models.channel_config import ChannelConfig
from msgbus.models.history import HistoryRecord


@pytest.fixture
def storage(tmp_path):
    return FileStorage(str(tmp_path))


def test_save_and_get_channel(storage):
    config = ChannelConfig(name="test_ch", type="bark", config={"server": "https://api.day.app/key", "secret": "my-secret"})
    storage.save_channel("test_ch", config)
    result = storage.get_channel("test_ch")
    assert result is not None
    assert result.name == "test_ch"
    assert result.type == "bark"
    assert result.config["server"] == "https://api.day.app/key"
    assert result.config["secret"] == "my-secret"


def test_get_nonexistent_channel(storage):
    assert storage.get_channel("nope") is None


def test_list_channels(storage):
    storage.save_channel("ch1", ChannelConfig(name="ch1", type="bark", config={"server": "s1"}))
    storage.save_channel("ch2", ChannelConfig(name="ch2", type="email", config={"host": "smtp.test.com"}))
    channels = storage.list_channels()
    assert len(channels) == 2
    names = {ch.name for ch in channels}
    assert names == {"ch1", "ch2"}


def test_delete_channels(storage):
    storage.save_channel("ch1", ChannelConfig(name="ch1", type="bark", config={"server": "s1"}))
    storage.save_channel("ch2", ChannelConfig(name="ch2", type="bark", config={"server": "s2"}))
    deleted = storage.delete_channels(["ch1", "ch3"])
    assert deleted == 1
    assert storage.get_channel("ch1") is None
    assert storage.get_channel("ch2") is not None


def test_save_and_query_history(storage):
    record = HistoryRecord(
        channel_name="test_ch", channel_type="bark",
        title="告警", content="CPU 超过 90%", from_="monitor",
        success=True, elapsed_ms=123.4,
    )
    storage.save_history(record)
    records, total = storage.query_history()
    assert total == 1
    assert records[0].channel_name == "test_ch"
    assert records[0].content == "CPU 超过 90%"
    assert records[0].success is True


def test_query_history_with_filters(storage):
    for i in range(5):
        storage.save_history(HistoryRecord(
            channel_name=f"ch{i}", channel_type="bark",
            title=f"标题{i}", content=f"内容{i}", from_="monitor",
            success=i % 2 == 0, elapsed_ms=100,
        ))

    records, total = storage.query_history(type_filter="success")
    assert total == 3

    records, total = storage.query_history(type_filter="error")
    assert total == 2

    records, total = storage.query_history(query="标题1")
    assert total == 1

    records, total = storage.query_history(from_filter="monitor")
    assert total == 5


def test_query_history_pagination(storage):
    for i in range(10):
        storage.save_history(HistoryRecord(
            channel_name=f"ch{i}", channel_type="bark",
            title=f"t{i}", content=f"c{i}", from_="src",
            success=True, elapsed_ms=100,
        ))
    records, total = storage.query_history(page=1, page_size=3)
    assert len(records) == 3
    assert total == 10

    records2, _ = storage.query_history(page=2, page_size=3)
    assert len(records2) == 3
    assert records2[0].channel_name != records[0].channel_name


def test_encrypted_storage_on_disk(storage):
    storage.save_channel("enc_test", ChannelConfig(
        name="enc_test", type="bark",
        config={"server": "https://api.day.app/key", "secret": "top-secret"},
    ))
    with open(os.path.join(storage._base_dir, "channels.json")) as f:
        raw = json.load(f)
    saved_secret = raw["channels"]["enc_test"]["config"]["secret"]
    assert "top-secret" not in saved_secret
    assert saved_secret.startswith("enc:")
