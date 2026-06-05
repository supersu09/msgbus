"""存储迁移测试"""
from msgbus.storage.file import FileStorage
from msgbus.storage.sqlite import SqliteStorage
from msgbus.storage.migration import migrate
from msgbus.models.channel_config import ChannelConfig
from msgbus.models.history import HistoryRecord


def test_file_to_sqlite(tmp_path):
    file_storage = FileStorage(str(tmp_path))
    file_storage.save_channel("ch1", ChannelConfig(name="ch1", type="bark", config={"server": "s1", "secret": "sec"}))
    file_storage.save_history(HistoryRecord(
        channel_name="ch1", channel_type="bark",
        title="test", content="hello", from_="src",
        success=True, elapsed_ms=100,
    ))

    db_path = str(tmp_path / "test.db")
    sqlite_storage = SqliteStorage(db_path)
    count = migrate(file_storage, sqlite_storage)
    assert count == 2

    ch = sqlite_storage.get_channel("ch1")
    assert ch is not None
    assert ch.config["secret"] == "sec"

    records, total = sqlite_storage.query_history()
    assert total == 1
    assert records[0].content == "hello"

    sqlite_storage.close()


def test_sqlite_to_file(tmp_path):
    db_path = str(tmp_path / "test.db")
    sqlite_storage = SqliteStorage(db_path)
    sqlite_storage.save_channel("ch1", ChannelConfig(name="ch1", type="bark", config={"server": "s1", "secret": "sec"}))
    sqlite_storage.save_history(HistoryRecord(
        channel_name="ch1", channel_type="bark",
        title="test", content="hello", from_="src",
        success=False, error_message="timeout", elapsed_ms=50,
    ))
    sqlite_storage.close()

    file_storage = FileStorage(str(tmp_path / "file_output"))
    sqlite_storage = SqliteStorage(db_path)
    count = migrate(sqlite_storage, file_storage)
    assert count == 2

    ch = file_storage.get_channel("ch1")
    assert ch is not None
    assert ch.config["secret"] == "sec"

    records, total = file_storage.query_history()
    assert total == 1
    assert records[0].content == "hello"
    assert records[0].success is False

    sqlite_storage.close()
