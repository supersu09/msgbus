"""Mock 消息服务器 —— 用于验证 webhook / url_scheme / socket 等消息通道

同时启动 HTTP + TCP + UDP 监听，接收所有请求并记录回显。
MQTT 模式可选（需要 paho-mqtt）。

用法:
    python -m server
    python -m server --http-port 9000 --tcp-port 9001 --udp-port 9002
"""
from __future__ import annotations

import argparse
import json
import logging
import socket
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Any, Optional
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger("server")

# ─── 请求记录 ────────────────────────────────────────────

_received: list[dict[str, Any]] = []
_lock = threading.Lock()


def _record(entry: dict[str, Any]) -> None:
    with _lock:
        _received.append(entry)
    logger.info(
        "[%s] %s %s",
        entry.get("protocol", "?"),
        entry.get("method", "-"),
        entry.get("path", entry.get("address", "")),
    )


def get_received() -> list[dict[str, Any]]:
    with _lock:
        return list(_received)


def clear_received() -> None:
    with _lock:
        _received.clear()


# ─── HTTP 回显服务 ───────────────────────────────────────

class _EchoHandler(BaseHTTPRequestHandler):
    """接收任意 HTTP 方法，记录请求详情，回显 JSON。"""

    def do_ANY(self) -> None:  # noqa: N802
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))) if self.headers.get("Content-Length") else b""
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        try:
            body_json = json.loads(body) if body else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            body_json = None

        sign_info: dict[str, str] = {}
        if "sign" in params:
            sign_info["timestamp"] = params.get("timestamp", [""])[0]
            sign_info["sign"] = params["sign"][0]
            sign_info["status"] = "signed"
        elif body_json and isinstance(body_json, dict) and "sign" in body_json:
            sign_info["timestamp"] = str(body_json.get("timestamp", ""))
            sign_info["sign"] = str(body_json["sign"])
            sign_info["status"] = "signed"

        entry = {
            "protocol": "HTTP",
            "method": self.command,
            "path": parsed.path,
            "query": {k: v[0] if len(v) == 1 else v for k, v in params.items()},
            "headers": dict(self.headers),
            "body_raw": body.decode("utf-8", errors="replace") if body else "",
            "body_json": body_json,
            "signature": sign_info or None,
            "remote": self.client_address[0],
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        _record(entry)

        response = {
            "ok": True,
            "message": "mock received",
            "echo": {
                "method": self.command,
                "path": parsed.path,
                "query": entry["query"],
                "body": body_json or body.decode("utf-8", errors="replace"),
                "headers": dict(self.headers),
                "signature": sign_info or None,
            },
        }

        payload = json.dumps(response, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("X-Mock-Server", "msgbus")
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_ANY
    do_POST = do_ANY
    do_PUT = do_ANY
    do_PATCH = do_ANY
    do_DELETE = do_ANY

    def log_message(self, format, *args):
        logger.debug("HTTP %s", format % args)


# ─── TCP 回显服务 ────────────────────────────────────────

def start_tcp(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen(5)
    sock.settimeout(1.0)

    def _handle(conn: socket.socket, addr: tuple[str, int]) -> None:
        try:
            data = conn.recv(8192)
            text = data.decode("utf-8", errors="replace")
            entry: dict[str, Any] = {
                "protocol": "TCP",
                "method": "TCP",
                "path": "",
                "body_raw": text,
                "remote": addr[0],
                "address": f"{addr[0]}:{addr[1]}",
                "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            try:
                entry["body_json"] = json.loads(text)
            except (json.JSONDecodeError, UnicodeDecodeError):
                entry["body_json"] = None
            _record(entry)

            response = json.dumps({
                "ok": True,
                "message": "mock received (TCP)",
                "echo": {"data": entry["body_json"] or text},
            }, ensure_ascii=False)
            conn.sendall(response.encode("utf-8"))
        except Exception:
            logger.exception("TCP handler error")
        finally:
            conn.close()

    def _serve():
        while True:
            try:
                conn, addr = sock.accept()
                conn.settimeout(5.0)
                threading.Thread(target=_handle, args=(conn, addr), daemon=True).start()
            except socket.timeout:
                continue
            except OSError:
                break

    threading.Thread(target=_serve, daemon=True, name="mock-tcp").start()
    logger.info("TCP 回显服务启动: %s:%d", host, port)
    return sock


# ─── UDP 回显服务 ────────────────────────────────────────

def start_udp(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.settimeout(1.0)

    def _serve():
        while True:
            try:
                data, addr = sock.recvfrom(8192)
                text = data.decode("utf-8", errors="replace")
                entry: dict[str, Any] = {
                    "protocol": "UDP",
                    "method": "UDP",
                    "path": "",
                    "body_raw": text,
                    "remote": addr[0],
                    "address": f"{addr[0]}:{addr[1]}",
                    "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                }
                try:
                    entry["body_json"] = json.loads(text)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    entry["body_json"] = None
                _record(entry)

                response = json.dumps({
                    "ok": True,
                    "message": "mock received (UDP)",
                    "echo": {"data": entry["body_json"] or text},
                }, ensure_ascii=False)
                sock.sendto(response.encode("utf-8"), addr)
            except socket.timeout:
                continue
            except OSError:
                break

    threading.Thread(target=_serve, daemon=True, name="mock-udp").start()
    logger.info("UDP 回显服务启动: %s:%d", host, port)
    return sock


# ─── MQTT subscriber（可选） ────────────────────────────

def start_mqtt(host: str, port: int) -> Optional[Any]:
    """启动 MQTT subscriber，连接外部 broker，订阅 # 通配符，记录消息。

    需要 paho-mqtt：pip install paho-mqtt
    """
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        logger.warning("MQTT 跳过: 需要 paho-mqtt (pip install paho-mqtt)")
        return None

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"msgbus_mock_{int(time.time())}",
    )

    def on_connect(cl, userdata, flags, rc, properties=None):
        if rc == 0:
            cl.subscribe("#")
            logger.info("MQTT subscriber 已连接，订阅所有主题")
        else:
            logger.warning("MQTT 连接失败: rc=%d", rc)

    def on_message(cl, userdata, msg):
        text = msg.payload.decode("utf-8", errors="replace")
        entry: dict[str, Any] = {
            "protocol": "MQTT",
            "method": "MQTT",
            "path": msg.topic,
            "body_raw": text,
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        try:
            entry["body_json"] = json.loads(text)
        except (json.JSONDecodeError, UnicodeDecodeError):
            entry["body_json"] = None
        _record(entry)

    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(host, port, 60)
        client.loop_start()
        logger.info("MQTT subscriber 启动: %s:%d", host, port)
        return client
    except Exception as exc:
        logger.warning("MQTT 连接失败: %s（需要外部 broker 如 mosquitto）", exc)
        return None


# ─── HTTP 服务启动 ──────────────────────────────────────

def start_http(host: str, port: int) -> HTTPServer:
    server = HTTPServer((host, port), _EchoHandler)
    threading.Thread(target=server.serve_forever, daemon=True, name="mock-http").start()
    logger.info("HTTP 回显服务启动: http://%s:%d", host, port)
    return server


# ─── 主入口 ─────────────────────────────────────────────

def run_server(
    http_port: int = 8888,
    tcp_port: int = 8889,
    udp_port: int = 8890,
    mqtt_host: str = "localhost",
    mqtt_port: int = 1883,
    enable_mqtt: bool = False,
    enable_tcp: bool = True,
    enable_udp: bool = True,
    host: str = "0.0.0.0",
) -> dict[str, Any]:
    """启动所有 mock 服务，返回服务实例 dict。"""
    servers: dict[str, Any] = {}
    servers["http"] = start_http(host, http_port)
    if enable_tcp:
        servers["tcp"] = start_tcp(host, tcp_port)
    if enable_udp:
        servers["udp"] = start_udp(host, udp_port)
    if enable_mqtt:
        mqtt_client = start_mqtt(mqtt_host, mqtt_port)
        if mqtt_client:
            servers["mqtt"] = mqtt_client
    return servers

## mosquitto -p 1883
## python -m server --mqtt --mqtt-host localhost --mqtt-port 1883
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Mock 消息服务器 —— 验证 webhook / url_scheme / socket 通道",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m server
  python -m server --no-tcp --no-udp --http-port 9000
  python -m server --mqtt --mqtt-host localhost --mqtt-port 1883
""",
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--http-port", type=int, default=8888)
    parser.add_argument("--tcp-port", type=int, default=8889)
    parser.add_argument("--udp-port", type=int, default=8890)
    parser.add_argument("--no-tcp", action="store_true")
    parser.add_argument("--no-udp", action="store_true")
    parser.add_argument("--mqtt", action="store_true")
    parser.add_argument("--mqtt-host", default="localhost")
    parser.add_argument("--mqtt-port", type=int, default=1883)

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )

    servers = run_server(
        http_port=args.http_port,
        tcp_port=args.tcp_port,
        udp_port=args.udp_port,
        mqtt_host=args.mqtt_host,
        mqtt_port=args.mqtt_port,
        enable_mqtt=args.mqtt,
        enable_tcp=not args.no_tcp,
        enable_udp=not args.no_udp,
        host=args.host,
    )

    tcp_label = f"║  TCP:   {args.host}:{args.tcp_port:<36} ║" if not args.no_tcp else ""
    udp_label = f"║  UDP:   {args.host}:{args.udp_port:<36} ║" if not args.no_udp else ""
    mqtt_label = f"║  MQTT:  {args.mqtt_host}:{args.mqtt_port:<34} ║" if args.mqtt else ""

    print()
    print("╔══════════════════════════════════════════════════╗")
    print("║        msgbus mock 消息服务器已启动              ║")
    print("╠══════════════════════════════════════════════════╣")
    print(f"║  HTTP:  http://{args.host}:{args.http_port:<30} ║")
    if tcp_label:
        print(tcp_label)
    if udp_label:
        print(udp_label)
    if mqtt_label:
        print(mqtt_label)
    print("╠══════════════════════════════════════════════════╣")
    print("║  所有收到的请求会实时打印在控制台                 ║")
    print("║  按 Ctrl+C 停止                                  ║")
    print("╚══════════════════════════════════════════════════╝")
    print()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n正在停止...")
        for name, srv in servers.items():
            if name == "http":
                srv.shutdown()
            elif name in ("tcp", "udp"):
                srv.close()
            elif name == "mqtt":
                srv.loop_stop()
                srv.disconnect()
        print("已停止。")
