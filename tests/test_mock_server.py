"""Mock 消息服务器测试"""
from __future__ import annotations

import json
import socket
import time
import urllib.request
import urllib.parse
import pytest

from server.app import run_server, get_received, clear_received


@pytest.fixture(autouse=True)
def _clean():
    clear_received()
    yield
    clear_received()


@pytest.fixture(scope="module")
def mock_servers():
    servers = run_server(
        http_port=28888,
        tcp_port=28889,
        udp_port=28890,
        enable_tcp=True,
        enable_udp=True,
        enable_mqtt=False,
        host="127.0.0.1",
    )
    time.sleep(0.3)
    yield servers
    servers["http"].shutdown()
    servers["tcp"].close()
    servers["udp"].close()


class TestHTTPMock:
    def test_post_json(self, mock_servers):
        data = json.dumps({"title": "test", "content": "hello"}).encode("utf-8")
        req = urllib.request.Request(
            "http://127.0.0.1:28888/test/post",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            body = json.loads(resp.read())
        assert body["ok"] is True
        assert body["echo"]["body"]["title"] == "test"

        received = get_received()
        assert len(received) >= 1
        entry = received[-1]
        assert entry["protocol"] == "HTTP"
        assert entry["method"] == "POST"

    def test_get_with_query(self, mock_servers):
        clear_received()
        url = "http://127.0.0.1:28888/test/get?msg=hello&from=test"
        with urllib.request.urlopen(url) as resp:
            body = json.loads(resp.read())
        assert body["ok"] is True
        assert body["echo"]["query"]["msg"] == "hello"

        received = get_received()
        assert len(received) == 1
        assert received[0]["method"] == "GET"

    def test_put_method(self, mock_servers):
        clear_received()
        data = b"put-data"
        req = urllib.request.Request(
            "http://127.0.0.1:28888/test/put",
            data=data,
            method="PUT",
        )
        with urllib.request.urlopen(req) as resp:
            body = json.loads(resp.read())
        assert body["ok"] is True
        assert body["echo"]["method"] == "PUT"

    def test_signature_params(self, mock_servers):
        clear_received()
        url = "http://127.0.0.1:28888/sign?timestamp=1234&sign=abc123"
        with urllib.request.urlopen(url) as resp:
            body = json.loads(resp.read())
        assert body["echo"]["signature"]["sign"] == "abc123"


class TestTCPMock:
    def test_tcp_send(self, mock_servers):
        clear_received()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        sock.connect(("127.0.0.1", 28889))
        sock.sendall(b'{"msg": "hello tcp"}')
        data = sock.recv(4096)
        sock.close()

        resp = json.loads(data)
        assert resp["ok"] is True

        received = get_received()
        assert len(received) == 1
        assert received[0]["protocol"] == "TCP"
        assert received[0]["body_json"]["msg"] == "hello tcp"


class TestUDPMock:
    def test_udp_send(self, mock_servers):
        clear_received()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(3)
        sock.sendto(b'{"msg": "hello udp"}', ("127.0.0.1", 28890))
        data, _ = sock.recvfrom(4096)
        sock.close()

        resp = json.loads(data)
        assert resp["ok"] is True

        received = get_received()
        assert len(received) == 1
        assert received[0]["protocol"] == "UDP"
        assert received[0]["body_json"]["msg"] == "hello udp"
