"""msgbus 统一 TUI：通道 / 历史 / 配置 一体化界面

单 App 单文件实现，不用 Widget 子类，所有 CSS 集中在 App.CSS，避免 Textual
多级 DEFAULT_CSS 冲突导致内容不显示的问题。
"""
from __future__ import annotations

import dataclasses
import json
from datetime import datetime
from typing import Optional

from rich.json import JSON as RichJSON
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from msgbus.cli.app import CONFIG_DIR, load_config
from msgbus.models.channel_config import ChannelConfig
from msgbus.models.channel_type import ChannelType
from msgbus.models.history import HistoryRecord

_SKIP_FIELDS: set[str] = set()
_PAGE_SIZE = 20

_FIELD_CHOICES: dict[str, dict[str, list[str]]] = {
    "feishu": {"msg_type": ["interactive", "text"]},
    "feishu_app": {
        "msg_type": ["interactive", "text"],
        "receive_id_type": ["user_id", "open_id", "union_id", "email", "chat_id"],
    },
    "wework_robot": {"msg_type": ["text", "markdown"]},
    "dingtalk_group_robot": {"msg_type": ["text", "markdown"]},
    "dingtalk_inner_robot": {"msg_key": ["sampleText", "sampleMarkdown"]},
    "bark": {"level": ["active", "timeSensitive", "passive"]},
    "socket": {"method": ["TCP", "UDP", "MQTT"], "uri_type": ["tcp", "ssl"]},
    "telegram": {
        "method": ["GET", "POST"],
        "parse_mode": ["TEXT", "HTML", "MarkdownV2"],
        "proxy_type": ["http", "socks5"],
    },
    "webhook": {"method": ["GET", "POST", "PUT", "PATCH"]},
}


def _get_channel_fields(channel_type: str) -> list[tuple[str, str, str]]:
    from msgbus.channels import (
        BarkChannel, DingtalkGroupRobotChannel, DingtalkInnerRobotChannel,
        EmailChannel, FeishuChannel, FeishuAppChannel, GotifyChannel,
        SocketChannel, TelegramChannel, UrlSchemeChannel, WebhookChannel,
        WeworkAgentChannel, WeworkRobotChannel,
    )
    cls_map = {
        "feishu": FeishuChannel, "feishu_app": FeishuAppChannel,
        "wework_robot": WeworkRobotChannel, "wework_agent": WeworkAgentChannel,
        "dingtalk_group_robot": DingtalkGroupRobotChannel,
        "dingtalk_inner_robot": DingtalkInnerRobotChannel,
        "webhook": WebhookChannel, "url_scheme": UrlSchemeChannel,
        "email": EmailChannel, "bark": BarkChannel,
        "gotify": GotifyChannel, "socket": SocketChannel,
        "telegram": TelegramChannel,
    }
    cls = cls_map.get(channel_type)
    if cls is None:
        return []
    result: list[tuple[str, str, str]] = []
    for f in dataclasses.fields(cls):
        if f.name in _SKIP_FIELDS or not f.init:
            continue
        default = f.default if f.default is not dataclasses.MISSING else ""
        result.append((f.name, str(f.type), str(default)))
    return result


def _flatten_config(cfg: dict, prefix: str = "") -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for k, v in cfg.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            rows.extend(_flatten_config(v, key))
        else:
            rows.append((key, "" if v is None else str(v)))
    return rows


# ── 弹窗 ──────────────────────────────────────────────────────

class ConfirmDialog(ModalScreen[bool]):
    BINDINGS = [("escape", "cancel", "取消")]
    DEFAULT_CSS = """
    ConfirmDialog > Vertical {
        padding: 1 2; width: 60; height: auto;
        border: thick $error; background: $surface;
    }
    .dlg-title { text-style: bold; margin-bottom: 1; }
    .dlg-msg { margin-bottom: 1; }
    .dlg-btns { height: auto; }
    .dlg-btns Button { margin-right: 1; }
    """

    def __init__(self, title: str, message: str) -> None:
        super().__init__()
        self._title = title
        self._message = message

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label(self._title, classes="dlg-title")
            yield Label(self._message, classes="dlg-msg")
            with Horizontal(classes="dlg-btns"):
                yield Button("确认", variant="error", id="yes")
                yield Button("取消", variant="default", id="no")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_cancel(self) -> None:
        self.dismiss(False)


class ChannelFormDialog(ModalScreen[Optional[ChannelConfig]]):
    BINDINGS = [("escape", "cancel", "取消"), ("ctrl+s", "save", "保存")]
    DEFAULT_CSS = """
    ChannelFormDialog > Vertical {
        padding: 1 2; width: 80; height: 100%;
        border: thick $primary; background: $surface;
    }
    .form-title { text-style: bold; margin-bottom: 1; }
    .form-btns { height: auto; margin-bottom: 1; }
    .form-btns Button { margin-right: 1; }
    #form-fields {
        height: 1fr; border: solid $primary-lighten-1; padding: 0 1;
    }
    .field-row { height: 3; width: 100%; }
    .field-label {
        width: 20; height: 3; padding-right: 1;
        text-align: right; color: $text-secondary;
    }
    .field-row Input, .field-row Select { width: 1fr; }
    """

    def __init__(self, mode: str, existing: Optional[ChannelConfig] = None) -> None:
        super().__init__()
        self._mode = mode
        self._existing = existing

    def compose(self) -> ComposeResult:
        with Vertical():
            if self._mode == "add":
                yield Label("新增通道", classes="form-title")
                with Horizontal(classes="field-row"):
                    yield Label("通道名称", classes="field-label")
                    yield Input(placeholder="输入通道名称", id="form-name")
                with Horizontal(classes="field-row"):
                    yield Label("通道类型", classes="field-label")
                    yield Select(
                        [(ct.value, ct.value) for ct in ChannelType],
                        prompt="选择通道类型", id="form-type-select",
                    )
            else:
                name = self._existing.name if self._existing else ""
                ch_type = self._existing.type if self._existing else ""
                yield Label(f"编辑通道: {name} ({ch_type})", classes="form-title")
            with Horizontal(classes="form-btns"):
                yield Button("保存 (Ctrl+S)", variant="success", id="form-save")
                yield Button("取消 (Esc)", variant="default", id="form-cancel")
            with VerticalScroll(id="form-fields"):
                pass

    def on_mount(self) -> None:
        if self._mode == "edit" and self._existing:
            self._render_fields(self._existing.type, self._existing.config)

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "form-type-select":
            self._render_fields(event.value, {})

    def _render_fields(self, channel_type: str, values: dict) -> None:
        container = self.query_one("#form-fields", VerticalScroll)
        container.remove_children()
        choices_map = _FIELD_CHOICES.get(channel_type, {})
        for name, type_str, default in _get_channel_fields(channel_type):
            current = values.get(name, default)
            field_choices = choices_map.get(name)
            is_bool = "bool" in type_str.lower()
            label_text = f"{name} ({','.join(field_choices)})" if field_choices else name
            lbl = Label(label_text, classes="field-label")
            if is_bool:
                widget: Input | Select = Select(
                    [("True", "True"), ("False", "False")], id=f"field-{name}",
                    value="True" if str(current).lower() in ("true", "1", "yes") else "False",
                )
            elif field_choices:
                select_value = current if current and current in field_choices else Select.BLANK
                widget = Select(
                    [(c, c) for c in field_choices],
                    prompt=f"选择 {name}",
                    id=f"field-{name}",
                    value=select_value,
                )
            else:
                widget = Input(value=str(current), placeholder=name, id=f"field-{name}")
            container.mount(Horizontal(lbl, widget, classes="field-row"))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "form-save":
            self._save()
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_save(self) -> None:
        self._save()

    def _save(self) -> None:
        if self._mode == "add":
            name = self.query_one("#form-name", Input).value.strip()
            if not name:
                return
            type_select = self.query_one("#form-type-select", Select)
            ch_type = type_select.value
            if not ch_type or ch_type == Select.BLANK:
                return
        else:
            name = self._existing.name
            ch_type = self._existing.type
        config_data: dict = {}
        if self._mode == "edit" and self._existing:
            config_data = dict(self._existing.config)
        for field_name, type_str, _ in _get_channel_fields(ch_type):
            try:
                widget = self.query_one(f"#field-{field_name}")
            except Exception:
                continue
            if isinstance(widget, Select):
                val = widget.value
                if val == Select.BLANK:
                    continue
            else:
                val = widget.value
            if val in ("", None):
                continue
            if "int" in type_str.lower():
                try:
                    val = int(val)
                except ValueError:
                    val = 0
            elif "bool" in type_str.lower():
                val = str(val).lower() in ("true", "1", "yes")
            config_data[field_name] = val
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        config = ChannelConfig(
            name=name, type=ch_type, config=config_data,
            created_at=now if self._mode == "add" else (self._existing.created_at if self._existing else now),
            updated_at=now,
        )
        self.dismiss(config)


class ExportDialog(ModalScreen[None]):
    BINDINGS = [("escape", "close", "关闭")]
    DEFAULT_CSS = """
    ExportDialog > Vertical {
        padding: 1 2; width: 80; height: auto; max-height: 70%;
        border: thick $success; background: $surface;
    }
    """

    def __init__(self, channel: ChannelConfig) -> None:
        super().__init__()
        self._channel = channel

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label(f"导出: {self._channel.name}", classes="form-title")
            data = {"type": self._channel.type, **self._channel.config}
            yield Static(RichJSON(json.dumps(data, ensure_ascii=False, indent=2)))
            yield Button("关闭", id="export-close")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)


# ── 主 App ────────────────────────────────────────────────────

class MsgbusTUI(App):
    """msgbus 统一 TUI：通道 / 历史 / 配置 三 Tab。"""

    TITLE = "msgbus"
    SUB_TITLE = "多通道消息总线"

    CSS = """
    Screen {
        layout: vertical;
        layers: base;
    }
    TabbedContent {
        height: 1fr;
        layers: base;
    }
    TabPane {
        height: 1fr;
        padding: 0 1;
        layers: base;
    }

    /* ── 通道 Tab ── */
    #channels {
        layout: vertical;
    }
    #ch-list {
        height: 1fr;
        min-height: 3;
    }
    #ch-detail {
        height: auto;
        max-height: 40%;
        border: solid $primary;
        padding: 0 1;
        margin-top: 1;
        overflow-y: auto;
    }
    #ch-status {
        height: 1;
        color: $text-muted;
    }

    /* ── 历史 Tab ── */
    #history {
        layout: vertical;
    }
    .hist-filter-row {
        height: 3;
    }
    .hist-filter-row Input {
        width: 1fr;
        margin-right: 1;
    }
    #hist-list {
        height: 1fr;
        min-height: 3;
    }
    #hist-detail {
        height: auto;
        max-height: 40%;
        border: solid $primary;
        padding: 0 1;
        margin-top: 1;
        overflow-y: auto;
    }
    #hist-status {
        height: 1;
        color: $text-muted;
    }

    /* ── 配置 Tab ── */
    #config {
        layout: vertical;
    }
    #config-info {
        height: auto;
        margin-bottom: 1;
        color: $text-muted;
    }
    #config-table {
        height: 1fr;
        min-height: 3;
    }
    """

    BINDINGS = [
        ("q", "quit", "退出"),
        ("1", "goto_tab('channels')", "通道"),
        ("2", "goto_tab('history')", "历史"),
        ("3", "goto_tab('config')", "配置"),
        Binding("a", "add_channel", "新增", show=False),
        Binding("e", "edit_channel", "编辑", show=False),
        Binding("d", "delete_channel", "删除", show=False),
        Binding("c", "export_channel", "导出", show=False),
        Binding("z", "prev_page", "上一页", show=False),
        Binding("x", "next_page", "下一页", show=False),
        Binding("r", "reload_current", "刷新", show=False),
    ]

    def __init__(self, storage: object, initial_tab: str = "channels") -> None:
        super().__init__()
        self._storage = storage
        self._initial_tab = initial_tab
        # 通道数据
        self._ch_all: list[ChannelConfig] = []
        self._ch_page = 1
        # 历史数据
        self._hi_records: list[HistoryRecord] = []
        self._hi_total = 0
        self._hi_page = 1

    # ── compose ──

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(id="tabs", initial=self._initial_tab):
            with TabPane("通道 (1)", id="channels"):
                yield DataTable(id="ch-list", cursor_type="row")
                yield Static("[dim]选择一条通道查看详情[/dim]", id="ch-detail")
                yield Static("", id="ch-status")
            with TabPane("历史 (2)", id="history"):
                with Horizontal(classes="hist-filter-row"):
                    yield Input(placeholder="搜索 title/content/from", id="hist-q")
                    yield Input(placeholder="状态: success / error", id="hist-type")
                    yield Input(placeholder="来源", id="hist-from")
                yield DataTable(id="hist-list", cursor_type="row")
                yield Static("[dim]选择一条记录查看详情[/dim]", id="hist-detail")
                yield Static("", id="hist-status")
            with TabPane("配置 (3)", id="config"):
                yield Static("", id="config-info")
                yield DataTable(id="config-table", cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        # 初始化历史表头（columns 必须在 mount 阶段就加好）
        self._init_history_table()
        self._refresh_channels()
        self._refresh_history()
        self._refresh_config()

    def _init_history_table(self) -> None:
        table = self.query_one("#hist-list", DataTable)
        table.clear(columns=True)
        table.add_columns("时间", "通道", "标题", "来源", "状态", "耗时")

    # ── Tab 切换 ──

    def action_goto_tab(self, tab_id: str) -> None:
        self.query_one("#tabs", TabbedContent).active = tab_id

    def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        tab_id = event.tabbed_content.active
        if tab_id == "channels":
            self._refresh_channels()
        elif tab_id == "history":
            self._refresh_history()
        elif tab_id == "config":
            self._refresh_config()
        # 推迟到下一帧重排，避免 DataTable 列挤压
        self.call_after_refresh(self._force_relayout, tab_id)

    def _force_relayout(self, tab_id: str) -> None:
        try:
            pane = self.query_one(f"#{tab_id}")
            pane.refresh(layout=True)
            for dt in pane.query(DataTable):
                dt.refresh(repaint=True)
        except Exception:
            pass

    def action_reload_current(self) -> None:
        active = self.query_one("#tabs", TabbedContent).active
        if active == "channels":
            self._refresh_channels()
        elif active == "history":
            self._refresh_history()
        elif active == "config":
            self._refresh_config()

    # ── 通道 ──

    def _refresh_channels(self) -> None:
        self._ch_all = self._storage.list_channels()
        total = len(self._ch_all)
        total_pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
        if self._ch_page > total_pages:
            self._ch_page = total_pages
        if self._ch_page < 1:
            self._ch_page = 1
        start = (self._ch_page - 1) * _PAGE_SIZE
        page = self._ch_all[start:start + _PAGE_SIZE]

        table = self.query_one("#ch-list", DataTable)
        table.clear(columns=True)
        table.add_columns("名称", "类型", "创建时间", "更新时间")
        for ch in page:
            table.add_row(ch.name, ch.type, ch.created_at, ch.updated_at)

        self.query_one("#ch-status", Static).update(
            f"第 {self._ch_page}/{total_pages} 页，共 {total} 个通道"
            "  z 上一页  x 下一页  a 新增  e 编辑  d 删除  c 导出"
        )

    def _ch_selected(self) -> Optional[ChannelConfig]:
        try:
            row = self.query_one("#ch-list", DataTable).cursor_row
        except Exception:
            return None
        idx = (self._ch_page - 1) * _PAGE_SIZE + row
        if 0 <= idx < len(self._ch_all):
            return self._ch_all[idx]
        return None

    def _ch_update_detail(self, channel: Optional[ChannelConfig]) -> None:
        detail = self.query_one("#ch-detail", Static)
        if channel is None:
            detail.update("[dim]选择一条通道查看详情[/dim]")
            return
        lines = [
            f"[bold]名称:[/bold] {channel.name}",
            f"[bold]类型:[/bold] {channel.type}",
            f"[bold]创建:[/bold] {channel.created_at}  [bold]更新:[/bold] {channel.updated_at}",
        ]
        if channel.config:
            cfg_lines = [
                f"  {k}: {json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}"
                for k, v in channel.config.items()
            ]
            lines.append("[bold]配置:[/bold]")
            lines.append("\n".join(cfg_lines))
        detail.update("\n".join(lines))

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "ch-list":
            self._ch_update_detail(self._ch_selected())
        elif event.data_table.id == "hist-list":
            row = event.cursor_row
            if 0 <= row < len(self._hi_records):
                self._hi_update_detail(self._hi_records[row])

    def action_prev_page(self) -> None:
        active = self.query_one("#tabs", TabbedContent).active
        if active == "channels" and self._ch_page > 1:
            self._ch_page -= 1
            self._refresh_channels()
        elif active == "history" and self._hi_page > 1:
            self._hi_page -= 1
            self._refresh_history()

    def action_next_page(self) -> None:
        active = self.query_one("#tabs", TabbedContent).active
        if active == "channels":
            total_pages = max(1, (len(self._ch_all) + _PAGE_SIZE - 1) // _PAGE_SIZE)
            if self._ch_page < total_pages:
                self._ch_page += 1
                self._refresh_channels()
        elif active == "history":
            total_pages = max(1, (self._hi_total + _PAGE_SIZE - 1) // _PAGE_SIZE)
            if self._hi_page < total_pages:
                self._hi_page += 1
                self._refresh_history()

    def action_add_channel(self) -> None:
        self.push_screen(ChannelFormDialog("add"), self._after_channel_save)

    def action_edit_channel(self) -> None:
        ch = self._ch_selected()
        if ch:
            self.push_screen(ChannelFormDialog("edit", existing=ch), self._after_channel_save)

    def _after_channel_save(self, config: Optional[ChannelConfig]) -> None:
        if config:
            self._storage.save_channel(config.name, config)
            self._refresh_channels()

    def action_delete_channel(self) -> None:
        ch = self._ch_selected()
        if not ch:
            return

        def after(confirmed: bool) -> None:
            if confirmed:
                self._storage.delete_channels([ch.name])
                self._refresh_channels()

        self.push_screen(ConfirmDialog("删除通道", f"确认删除通道 '{ch.name}'？"), after)

    def action_export_channel(self) -> None:
        ch = self._ch_selected()
        if ch:
            self.push_screen(ExportDialog(ch))

    # ── 历史 ──

    def _hi_filters(self) -> tuple[Optional[str], Optional[str], Optional[str]]:
        try:
            q = self.query_one("#hist-q", Input).value.strip() or None
            t = self.query_one("#hist-type", Input).value.strip() or None
            f = self.query_one("#hist-from", Input).value.strip() or None
        except Exception:
            q = t = f = None
        if t and t not in ("success", "error"):
            t = None
        return q, t, f

    def _refresh_history(self) -> None:
        q, t, f = self._hi_filters()
        self._hi_records, self._hi_total = self._storage.query_history(
            page=self._hi_page, page_size=_PAGE_SIZE,
            query=q, type_filter=t, from_filter=f,
        )
        table = self.query_one("#hist-list", DataTable)
        table.clear(columns=True)
        table.add_columns("时间", "通道", "标题", "来源", "状态", "耗时")
        for r in self._hi_records:
            status = "✓" if r.success else "✗"
            title_short = r.title[:25] + "..." if len(r.title) > 25 else r.title
            table.add_row(r.created_at, r.channel_name, title_short, r.from_, status, f"{r.elapsed_ms:.0f}ms")

        total_pages = max(1, (self._hi_total + _PAGE_SIZE - 1) // _PAGE_SIZE)
        flt = []
        if q: flt.append(f"搜索: {q}")
        if t: flt.append(f"状态: {t}")
        if f: flt.append(f"来源: {f}")
        suffix = f"  |  {', '.join(flt)}" if flt else ""
        self.query_one("#hist-status", Static).update(
            f"第 {self._hi_page}/{total_pages} 页，共 {self._hi_total} 条记录"
            f"  z 上一页  x 下一页  r 刷新{suffix}"
        )

    def _hi_update_detail(self, record: Optional[HistoryRecord]) -> None:
        detail = self.query_one("#hist-detail", Static)
        if record is None:
            detail.update("[dim]选择一条记录查看详情[/dim]")
            return
        status = "[green]成功[/green]" if record.success else f"[red]失败: {record.error_message}[/red]"
        lines = [
            f"[bold]标题:[/bold] {record.title}",
            f"[bold]通道:[/bold] {record.channel_name} ({record.channel_type})",
            f"[bold]来源:[/bold] {record.from_}",
            f"[bold]状态:[/bold] {status}  |  耗时 {record.elapsed_ms:.0f}ms",
            f"[bold]时间:[/bold] {record.created_at}",
        ]
        if record.content:
            preview = record.content[:500] + ("..." if len(record.content) > 500 else "")
            lines.append(f"\n[bold]内容:[/bold]\n{preview}")
        detail.update("\n".join(lines))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id in ("hist-q", "hist-type", "hist-from"):
            self._hi_page = 1
            self._refresh_history()

    # ── 配置 ──

    def _refresh_config(self) -> None:
        try:
            cfg = load_config()
        except Exception as exc:
            self.query_one("#config-info", Static).update(f"[red]读取配置失败: {exc}[/red]")
            return
        backend = cfg.get("storage", {}).get("backend", "file")
        level = cfg.get("log", {}).get("level", "INFO")
        self.query_one("#config-info", Static).update(
            f"配置目录: {CONFIG_DIR}    存储后端: {backend}    日志级别: {level}"
            "    [dim](变更请用 `msgbus config set`)[/dim]"
        )
        table = self.query_one("#config-table", DataTable)
        table.clear(columns=True)
        table.add_columns("键", "值")
        for k, v in _flatten_config(cfg):
            table.add_row(k, v)


def run_tui(storage: object, initial_tab: str = "channels") -> None:
    """启动 msgbus TUI。"""
    app = MsgbusTUI(storage, initial_tab=initial_tab)
    app.run()
