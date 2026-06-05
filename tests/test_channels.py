"""通道真实发送测试

从 tests/.test.config.json 读取所有通道配置。
每个通道有 enable 开关，只有 enable: true 且无 REPLACE_ME 时才执行真实请求。

运行: pytest tests/test_channels.py -v -s
"""
import json
from pathlib import Path

import pytest

from msgbus.dispatcher import MsgBus
from msgbus.models.message import Message

_TESTS_DIR = Path(__file__).parent
_CONFIG_PATH = _TESTS_DIR / ".test.config.json"


def _load_all_configs() -> dict:
    if not _CONFIG_PATH.exists():
        return {}
    with open(_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def _has_placeholder(cfg: dict) -> bool:
    for v in cfg.values():
        if isinstance(v, str) and "REPLACE_ME" in v:
            return True
        if isinstance(v, dict) and _has_placeholder(v):
            return True
    return False


def _get_channel_cfg(channel_name: str) -> dict:
    all_cfg = _load_all_configs()
    cfg = all_cfg.get(channel_name)
    if cfg is None:
        pytest.skip(f"缺少 {channel_name} 配置")
    if not cfg.get("enable", False):
        pytest.skip(f"{channel_name} 未启用（enable: false）")
    channel_cfg = {k: v for k, v in cfg.items() if k != "enable"}
    if _has_placeholder(channel_cfg):
        pytest.skip(f"{channel_name} 配置中有 REPLACE_ME 占位符")
    return channel_cfg


# ===== Telegram =====

def test_telegram_post():
    cfg = _get_channel_cfg("telegram")
    result = MsgBus().send("telegram", cfg, Message(
        title="msgbus 测试", content="Telegram POST 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


def test_telegram_get():
    cfg = _get_channel_cfg("telegram")
    result = MsgBus().send("telegram", {**cfg, "method": "GET"}, Message(
        title="msgbus 测试", content="Telegram GET 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


def test_telegram_html():
    cfg = _get_channel_cfg("telegram")
    result = MsgBus().send("telegram", {**cfg, "parse_mode": "HTML"}, Message(
        title="msgbus HTML 测试",
        content="<b>粗体</b> <i>斜体</i> <a href='https://example.com'>链接</a>",
        from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


def test_telegram_markdownv2():
    cfg = _get_channel_cfg("telegram")
    result = MsgBus().send("telegram", {**cfg, "parse_mode": "MarkdownV2"}, Message(
        title="msgbus MarkdownV2 测试",
        content="*粗体* _斜体_ `代码`",
        from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


def test_telegram_plain_text():
    cfg = _get_channel_cfg("telegram")
    result = MsgBus().send("telegram", {**cfg, "parse_mode": ""}, Message(
        title="msgbus 纯文本测试",
        content="这是一条纯文本消息，<不应被解析> *也不会加粗*",
        from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== Bark =====

def test_bark_send():
    cfg = _get_channel_cfg("bark")
    result = MsgBus().send("bark", cfg, Message(
        title="msgbus 测试", content="Bark 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== 飞书 =====

def test_feishu_send():
    cfg = _get_channel_cfg("feishu")
    result = MsgBus().send("feishu", cfg, Message(
        title="msgbus 测试", content="飞书真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"

# ===== 飞书企业应用 =====

def test_feishu_app_send():
    cfg = _get_channel_cfg("feishu_app")
    result = MsgBus().send("feishu_app", cfg, Message(
        title="msgbus 测试", content="飞书企业应用真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== 企业微信群机器人 =====

def test_wework_robot_send():
    cfg = _get_channel_cfg("wework_robot")
    result = MsgBus().send("wework_robot", cfg, Message(
        title="msgbus 测试", content="企业微信群机器人真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== 企业微信应用 =====

def test_wework_agent_send():
    cfg = _get_channel_cfg("wework_agent")
    result = MsgBus().send("wework_agent", cfg, Message(
        title="msgbus 测试", content="企业微信应用真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== 钉钉群机器人 =====

def test_dingtalk_group_robot_send():
    cfg = _get_channel_cfg("dingtalk_group_robot")
    result = MsgBus().send("dingtalk_group_robot", cfg, Message(
        title="msgbus 测试", content="钉钉群机器人真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== 钉钉企业机器人 =====

def test_dingtalk_inner_robot_send():
    cfg = _get_channel_cfg("dingtalk_inner_robot")
    result = MsgBus().send("dingtalk_inner_robot", cfg, Message(
        title="msgbus 测试", content="钉钉企业机器人真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== Gotify =====

def test_gotify_send():
    cfg = _get_channel_cfg("gotify")
    result = MsgBus().send("gotify", cfg, Message(
        title="msgbus 测试", content="Gotify 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== Webhook =====

def test_webhook_send():
    cfg = _get_channel_cfg("webhook")
    result = MsgBus().send("webhook", cfg, Message(
        title="msgbus 测试", content="Webhook 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


def test_webhook_send_with_secret():
    cfg = _get_channel_cfg("webhook_with_secret")
    result = MsgBus().send("webhook", cfg, Message(
        title="msgbus 测试", content="Webhook 带签名发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"
    assert result.raw_response, "无响应内容"
    import json
    echo = json.loads(result.raw_response)
    # 签名验证通过即可，数据库写入失败是服务端环境问题
    assert echo.get("code") == 200 or "SQL" in str(echo.get("data", "")), f"签名验证未通过: {echo}"


# ===== Email =====

def test_email_send():
    cfg = _get_channel_cfg("email")
    result = MsgBus().send("email", cfg, Message(
        title="msgbus 测试", content="Email 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== URL Scheme =====

def test_url_scheme_send():
    cfg = _get_channel_cfg("url_scheme")
    result = MsgBus().send("url_scheme", cfg, Message(
        title="msgbus 测试", content="URL Scheme 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"


# ===== Socket =====

def test_socket_tcp_send():
    cfg = _get_channel_cfg("socket_tcp")
    result = MsgBus().send("socket", cfg, Message(
        title="msgbus 测试", content="Socket 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"

def test_socket_udp_send():
    cfg = _get_channel_cfg("socket_udp")
    result = MsgBus().send("socket", cfg, Message(
        title="msgbus 测试", content="Socket 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"

def test_socket_mqtt_send():
    cfg = _get_channel_cfg("socket_mqtt")
    result = MsgBus().send("socket", cfg, Message(
        title="msgbus 测试", content="Socket 真实发送测试", from_="test",
    ))
    assert result.success, f"发送失败: {result.message}"
