"""SQLite 存储测试"""

import pytest
from msgbus.storage.sqlite import SqliteStorage
from msgbus.models.channel_config import ChannelConfig
from msgbus.models.history import HistoryRecord


@pytest.fixture
def storage(tmp_path):
    db_path = str(tmp_path / "test.db")
    s = SqliteStorage(db_path)
    yield s
    s.close()


def test_save_and_get_channel(storage):
    storage.save_channel("test_ch", ChannelConfig(name="test_ch", type="feishu", config={"webhook": "https://example.com", "secret": "s"}))
    result = storage.get_channel("test_ch")
    assert result is not None
    assert result.name == "test_ch"
    assert result.config["secret"] == "s"


def test_list_channels(storage):
    storage.save_channel("ch1", ChannelConfig(name="ch1", type="bark", config={"server": "s1"}))
    storage.save_channel("ch2", ChannelConfig(name="ch2", type="email", config={"host": "h"}))
    assert len(storage.list_channels()) == 2


def test_delete_channels(storage):
    storage.save_channel("ch1", ChannelConfig(name="ch1", type="bark", config={"server": "s"}))
    storage.save_channel("ch2", ChannelConfig(name="ch2", type="bark", config={"server": "s"}))
    assert storage.delete_channels(["ch1"]) == 1
    assert storage.get_channel("ch1") is None


def test_save_and_query_history(storage):
    storage.save_history(HistoryRecord(
        channel_name="ch1", channel_type="bark",
        title="test", content="hello", from_="src",
        success=True, elapsed_ms=50,
    ))
    records, total = storage.query_history()
    assert total == 1
    assert records[0].content == "hello"


def test_query_history_filters(storage):
    for i in range(6):
        storage.save_history(HistoryRecord(
            channel_name=f"ch{i}", channel_type="bark",
            title=f"t{i}", content=f"c{i}", from_="src" if i < 3 else "other",
            success=i % 2 == 0, elapsed_ms=100,
        ))
    _, total = storage.query_history(type_filter="success")
    assert total == 3

    _, total = storage.query_history(from_filter="src")
    assert total == 3

    _, total = storage.query_history(query="t0")
    assert total == 1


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
