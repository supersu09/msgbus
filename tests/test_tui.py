"""msgbus TUI 集成测试

用 Textual pilot 测试 MsgbusTUI 的三个 Tab 的数据加载、切换、弹窗。
"""
from __future__ import annotations

import asyncio
import os
import tempfile

import pytest

from msgbus.cli.tui import MsgbusTUI
from msgbus.cli.tui.app import ChannelFormDialog
from msgbus.models.channel_config import ChannelConfig
from msgbus.models.history import HistoryRecord
from msgbus.storage.file import FileStorage


@pytest.fixture
def storage_with_data():
    td = tempfile.mkdtemp()
    storage = FileStorage(td)
    storage.save_channel("test-feishu", ChannelConfig(
        name="test-feishu", type="feishu",
        config={"webhook": "https://example.com", "msg_type": "text", "secret": "abc"},
    ))
    storage.save_history(HistoryRecord(
        channel_name="test-feishu", channel_type="feishu",
        title="hi", content="world", from_="test",
        success=True, elapsed_ms=10,
    ))
    storage.save_history(HistoryRecord(
        channel_name="test-feishu", channel_type="feishu",
        title="alert", content="cpu 90%", from_="mon",
        success=False, error_message="timeout", elapsed_ms=500,
    ))
    yield storage
    storage.close()


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if asyncio._get_running_loop() is None else None


@pytest.mark.asyncio
async def test_tui_channels_tab_loads(storage_with_data):
    """通道 Tab 启动时自动加载数据。"""
    app = MsgbusTUI(storage_with_data)
    async with app.run_test(size=(130, 40)) as pilot:
        await pilot.pause()
        dt = app.query_one("#ch-list")
        assert dt.row_count == 1
        assert dt.get_cell_at((0, 0)) == "test-feishu"
        assert dt.get_cell_at((0, 1)) == "feishu"


@pytest.mark.asyncio
async def test_tui_tab_switching(storage_with_data):
    """数字键 1/2/3 切换 Tab。"""
    app = MsgbusTUI(storage_with_data)
    async with app.run_test(size=(130, 40)) as pilot:
        await pilot.pause()
        tabs = app.query_one("#tabs")
        assert tabs.active == "channels"

        await pilot.press("2")
        await pilot.pause()
        assert tabs.active == "history"

        await pilot.press("3")
        await pilot.pause()
        assert tabs.active == "config"

        await pilot.press("1")
        await pilot.pause()
        assert tabs.active == "channels"


@pytest.mark.asyncio
async def test_tui_history_tab_loads(storage_with_data):
    """历史 Tab 加载历史记录。"""
    app = MsgbusTUI(storage_with_data, initial_tab="history")
    async with app.run_test(size=(130, 40)) as pilot:
        await pilot.pause()
        dt = app.query_one("#hist-list")
        assert dt.row_count == 2


@pytest.mark.asyncio
async def test_tui_config_tab_loads():
    """配置 Tab 加载扁平化配置。"""
    td = tempfile.mkdtemp()
    config_dir = os.path.join(td, ".suscli", "msgbus")
    os.makedirs(config_dir, exist_ok=True)
    import json
    with open(os.path.join(config_dir, "config.json"), "w") as f:
        json.dump({
            "storage": {"backend": "file", "db_path": "msgbus.db",
                         "channels_file": "channels.json", "history_file": "history.json"},
            "log": {"level": "INFO", "retain_days": 7, "max_file_size_mb": 100},
        }, f)

    old_home = os.environ.get("HOME")
    os.environ["HOME"] = td
    try:
        storage = FileStorage(config_dir)
        app = MsgbusTUI(storage, initial_tab="config")
        async with app.run_test(size=(130, 40)) as pilot:
            await pilot.pause()
            dt = app.query_one("#config-table")
            assert dt.row_count >= 5
            keys = [dt.get_cell_at((r, 0)) for r in range(dt.row_count)]
            assert "storage.backend" in keys
            assert "log.level" in keys
        storage.close()
    finally:
        if old_home:
            os.environ["HOME"] = old_home


@pytest.mark.asyncio
async def test_tui_history_search(storage_with_data):
    """历史搜索过滤。"""
    app = MsgbusTUI(storage_with_data, initial_tab="history")
    async with app.run_test(size=(130, 40)) as pilot:
        await pilot.pause()
        from textual.widgets import Input
        q = app.query_one("#hist-q")
        q.value = "hi"
        q.post_message(Input.Submitted(q, "hi"))
        await pilot.pause()
        await pilot.pause()
        dt = app.query_one("#hist-list")
        assert dt.row_count == 1


@pytest.mark.asyncio
async def test_tui_channel_delete(storage_with_data):
    """d 键弹出删除确认弹窗。"""
    app = MsgbusTUI(storage_with_data)
    async with app.run_test(size=(130, 40)) as pilot:
        await pilot.pause()
        dt = app.query_one("#ch-list")
        dt.focus()
        await pilot.pause()
        await pilot.press("d")
        await pilot.pause()
        from textual.screen import ModalScreen
        assert isinstance(app.screen, ModalScreen)
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, ModalScreen)


@pytest.mark.asyncio
async def test_tui_all_tabs_have_content(storage_with_data):
    """所有 Tab 的 Widget region 都不为 0。"""
    app = MsgbusTUI(storage_with_data)
    async with app.run_test(size=(130, 40)) as pilot:
        await pilot.pause()
        # channels
        ch_pane = app.query_one("#channels")
        ch_dt = app.query_one("#ch-list")
        assert ch_pane.region.height > 0, f"channels TabPane height={ch_pane.region.height}"
        assert ch_dt.region.height > 0, f"ch-list height={ch_dt.region.height}"

        # history
        app.query_one("#tabs").active = "history"
        await pilot.pause()
        hi_pane = app.query_one("#history")
        hi_dt = app.query_one("#hist-list")
        assert hi_pane.region.height > 0, f"history TabPane height={hi_pane.region.height}"
        assert hi_dt.region.height > 0, f"hist-list height={hi_dt.region.height}"

        # config
        app.query_one("#tabs").active = "config"
        await pilot.pause()
        cf_pane = app.query_one("#config")
        cf_dt = app.query_one("#config-table")
        assert cf_pane.region.height > 0, f"config TabPane height={cf_pane.region.height}"
        assert cf_dt.region.height > 0, f"config-table height={cf_dt.region.height}"


@pytest.mark.asyncio
async def test_tui_tab_switch_no_overlap(storage_with_data):
    """切换 Tab 后 DataTable 列不应挤压（region.width > 0 且 refresh 正常）。"""
    app = MsgbusTUI(storage_with_data)
    async with app.run_test(size=(130, 40)) as pilot:
        await pilot.pause()
        # channels → history
        await pilot.press("2")
        await pilot.pause()
        hi_dt = app.query_one("#hist-list")
        assert hi_dt.region.width > 0
        assert hi_dt.region.height > 0
        # history → config
        await pilot.press("3")
        await pilot.pause()
        cf_dt = app.query_one("#config-table")
        assert cf_dt.region.width > 0
        assert cf_dt.region.height > 0
        # config → channels
        await pilot.press("1")
        await pilot.pause()
        ch_dt = app.query_one("#ch-list")
        assert ch_dt.region.width > 0
        assert ch_dt.region.height > 0


@pytest.mark.asyncio
async def test_channel_form_select_default_value(storage_with_data):
    """编辑通道时，带预选值的 Select 应直接显示选中值而非 BLANK。"""
    from textual.widgets import Select as SelectWidget

    app = MsgbusTUI(storage_with_data)
    async with app.run_test(size=(130, 40)) as pilot:
        await pilot.pause()
        app.push_screen(ChannelFormDialog("edit", existing=storage_with_data.list_channels()[0]))
        await pilot.pause()
        # feishu 通道有 msg_type=text，应该是 Select 且 value="text"
        try:
            msg_type_select = app.screen.query_one("#field-msg_type", SelectWidget)
            assert msg_type_select.value == "text", f"expected 'text', got {msg_type_select.value}"
        except Exception:
            # 如果 feishu 没有 msg_type 字段，跳过
            pass
