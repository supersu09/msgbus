"""Socket 消息通道：TCP / UDP / MQTT"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import socket
import time
import urllib.parse
from dataclasses import dataclass
from typing import Any, ClassVar

from msgbus.channels.base import BaseChannel
from msgbus.models.message import Message
from msgbus.models.result import SendResult

logger = logging.getLogger(__name__)


def _escape_json_value(s: str) -> str:
    return json.dumps(s)[1:-1]


@dataclass
class SocketChannel(BaseChannel):
    """Socket 通道，支持 TCP / UDP / MQTT。

    配置：
        method:            TCP | UDP | MQTT，默认 MQTT
        address:           服务器地址（必填）
        port:              端口号（必填）
        msg_template:      消息模板，支持 [from]/[content]/[timestamp] 等占位符
        secret:            HmacSHA256 签名密钥（可选）
        response:          成功应答关键字（可选，用于判断发送是否成功）
        timeout:           超时秒数，默认 10

    MQTT 专属：
        username:           MQTT 用户名（可选）
        password:           MQTT 密码（可选）
        out_message_topic:  发送主题（必填）
        in_message_topic:   接收响应主题（可选）
        client_id:          客户端 ID（可选，留空则随机）
        qos:                QoS 级别，0/1/2，默认 0
        retained:           是否保留消息，默认 False
        uri_type:           通信方式，tcp | ssl，默认 tcp
        path:               WebSocket 路径（可选，如 /mqtt）
    """

    CHANNEL_NAME: ClassVar[str] = "socket"

    method: str = "MQTT"
    address: str = ""
    port: int = 0
    msg_template: str = ""
    secret: str = ""
    response: str = ""
    timeout: int = 10

    # MQTT 专属
    username: str = ""
    password: str = ""
    out_message_topic: str = ""
    in_message_topic: str = ""
    client_id: str = ""
    qos: int = 0
    retained: bool = False
    uri_type: str = "tcp"
    path: str = ""

    def send(self, message: Message) -> SendResult:
        content = message.content
        from_ = message.from_
        ts = str(int(time.time() * 1000))

        # 计算签名
        sign = ""
        if self.secret:
            string_to_sign = f"{ts}\n{self.secret}"
            sign_data = hmac.new(
                self.secret.encode("utf-8"),
                string_to_sign.encode("utf-8"),
                hashlib.sha256,
            ).digest()
            sign = urllib.parse.quote_plus(base64.b64encode(sign_data).decode("utf-8"))

        # 渲染消息模板
        rendered = self._render_template(self.msg_template or '{"msg": "[msg]"}', from_, content, ts, sign)

        self._log_send(f"{self.method.lower()}://{self.address}:{self.port}", rendered)

        method_upper = self.method.upper()
        if method_upper == "TCP":
            return self._send_tcp(rendered)
        elif method_upper == "UDP":
            return self._send_udp(rendered)
        elif method_upper == "MQTT":
            return self._send_mqtt(rendered)
        else:
            return SendResult(
                success=False,
                message=f"unsupported method: {self.method}",
                channel_name=self.CHANNEL_NAME,
            )

    def _render_template(self, template: str, from_: str, content: str, ts: str, sign: str) -> str:
        """根据模板是否为 JSON 格式，选择不同的转义方式。"""
        is_json = template.strip().startswith("{")
        if is_json:
            return (
                template.replace("[from]", _escape_json_value(from_))
                .replace("[content]", _escape_json_value(content))
                .replace("[msg]", _escape_json_value(content))
                .replace("[org_content]", _escape_json_value(content))
                .replace("[title]", _escape_json_value(from_))
                .replace("[timestamp]", ts)
                .replace("[sign]", sign)
            )
        else:
            return (
                template.replace("[from]", urllib.parse.quote(from_, safe=""))
                .replace("[content]", urllib.parse.quote(content, safe=""))
                .replace("[msg]", urllib.parse.quote(content, safe=""))
                .replace("[org_content]", urllib.parse.quote(content, safe=""))
                .replace("[title]", urllib.parse.quote(from_, safe=""))
                .replace("[timestamp]", ts)
                .replace("[sign]", sign)
                .replace("\n", "%0A")
            )

    def _check_response(self, data: str) -> bool:
        """判断响应是否匹配成功条件。"""
        if not self.response:
            return True
        return self.response in data

    def _send_tcp(self, message: str) -> SendResult:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(self.timeout)
                sock.connect((self.address, self.port))
                sock.sendall(message.encode("utf-8"))

                if not self.response:
                    return SendResult(success=True, message="ok", channel_name=self.CHANNEL_NAME)

                # 等待响应
                data = sock.recv(4096).decode("utf-8", errors="replace")
                success = self._check_response(data)
                return SendResult(
                    success=success,
                    message="ok" if success else f"response not matched: {data[:200]}",
                    raw_response=data,
                    channel_name=self.CHANNEL_NAME,
                )
        except Exception as exc:
            logger.exception("[%s] TCP send failed", self.CHANNEL_NAME)
            return SendResult(success=False, message=self.wrap_error(exc, self.CHANNEL_NAME), channel_name=self.CHANNEL_NAME)

    def _send_udp(self, message: str) -> SendResult:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(self.timeout)
                sock.sendto(message.encode("utf-8"), (self.address, self.port))

                if not self.response:
                    return SendResult(success=True, message="ok", channel_name=self.CHANNEL_NAME)

                # 等待 UDP 响应（ACK）
                data, _ = sock.recvfrom(4096)
                text = data.decode("utf-8", errors="replace")
                success = self._check_response(text)
                return SendResult(
                    success=success,
                    message="ok" if success else f"response not matched: {text[:200]}",
                    raw_response=text,
                    channel_name=self.CHANNEL_NAME,
                )
        except socket.timeout:
            return SendResult(
                success=False,
                message="UDP ACK timeout",
                channel_name=self.CHANNEL_NAME,
            )
        except Exception as exc:
            logger.exception("[%s] UDP send failed", self.CHANNEL_NAME)
            return SendResult(success=False, message=self.wrap_error(exc, self.CHANNEL_NAME), channel_name=self.CHANNEL_NAME)

    def _send_mqtt(self, message: str) -> SendResult:
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            return SendResult(
                success=False,
                message="paho-mqtt is required for MQTT: pip install paho-mqtt",
                channel_name=self.CHANNEL_NAME,
            )

        try:
            result_holder: dict[str, Any] = {}

            def on_connect(client, userdata, flags, rc, properties=None):
                if rc != 0:
                    result_holder["error"] = f"connect failed: rc={rc}"
                    client.disconnect()
                    return
                if self.in_message_topic:
                    client.subscribe(self.in_message_topic)
                client.publish(
                    self.out_message_topic,
                    message.encode("utf-8"),
                    qos=self.qos,
                    retain=self.retained,
                )
                if not self.response or self.retained:
                    result_holder["success"] = True
                    client.disconnect()

            def on_message(client, userdata, msg):
                text = msg.payload.decode("utf-8", errors="replace")
                result_holder["response"] = text
                if not self.response or self.response in text:
                    result_holder["success"] = True
                else:
                    result_holder["success"] = False
                    result_holder["error"] = f"response not matched: {text[:200]}"
                client.disconnect()

            def on_publish(client, userdata, mid, rc=None, properties=None):
                if not self.response:
                    result_holder["success"] = True
                    client.disconnect()

            client_id = self.client_id or f"msgbus_{int(time.time())}"
            client = mqtt.Client(
                callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                client_id=client_id,
            )
            client.on_connect = on_connect
            client.on_message = on_message
            client.on_publish = on_publish

            if self.username:
                client.username_pw_set(self.username, self.password)

            scheme = self.uri_type if self.uri_type else "tcp"
            broker = f"{scheme}://{self.address}:{self.port}"
            if self.path:
                broker += self.path

            client.connect_async(self.address, self.port, 60)
            client.loop_start()

            # 等待结果
            deadline = time.time() + self.timeout
            while time.time() < deadline:
                if "success" in result_holder or "error" in result_holder:
                    break
                time.sleep(0.1)

            client.loop_stop()

            if "error" in result_holder:
                return SendResult(
                    success=False,
                    message=result_holder["error"],
                    raw_response=result_holder.get("response"),
                    channel_name=self.CHANNEL_NAME,
                )

            if result_holder.get("success"):
                return SendResult(
                    success=True,
                    message="ok",
                    raw_response=result_holder.get("response"),
                    channel_name=self.CHANNEL_NAME,
                )

            return SendResult(
                success=False,
                message="MQTT timeout",
                channel_name=self.CHANNEL_NAME,
            )
        except Exception as exc:
            logger.exception("[%s] MQTT send failed", self.CHANNEL_NAME)
            return SendResult(success=False, message=self.wrap_error(exc, self.CHANNEL_NAME), channel_name=self.CHANNEL_NAME)
