"""错误包装测试"""
import socket
from unittest.mock import Mock

import requests
from msgbus.channels.base import BaseChannel


def test_connection_error():
    exc = requests.ConnectionError("refused")
    assert "无法连接" in BaseChannel.wrap_error(exc)


def test_timeout_error():
    exc = requests.Timeout("timed out")
    assert "超时" in BaseChannel.wrap_error(exc)


def test_http_401():
    resp = Mock(status_code=401)
    exc = requests.HTTPError(response=resp)
    assert "认证失败" in BaseChannel.wrap_error(exc)


def test_http_500():
    resp = Mock(status_code=500)
    exc = requests.HTTPError(response=resp)
    assert "服务器内部错误" in BaseChannel.wrap_error(exc)


def test_http_404():
    resp = Mock(status_code=404)
    exc = requests.HTTPError(response=resp)
    assert "拒绝" in BaseChannel.wrap_error(exc)


def test_socket_timeout():
    exc = socket.timeout("timeout")
    assert "Socket 连接超时" in BaseChannel.wrap_error(exc)


def test_connection_refused():
    exc = ConnectionRefusedError("refused")
    assert "连接被拒绝" in BaseChannel.wrap_error(exc)


def test_generic_error():
    exc = ValueError("some weird error")
    msg = BaseChannel.wrap_error(exc)
    assert "发送失败" in msg
    assert "some weird error" in msg
