# msgbus

多通道消息发送库，从 [SmsForwarder](https://github.com/pppscn/SmsForwarder) 的 Kotlin 实现翻译而来，可独立使用。

> Bark/Gotify/Socket 通道使用 MQTT 模式需要额外安装 `paho-mqtt`，Bark 加密模式需要 `cryptography`。

## 支持的通道

| 通道 | 类型标识 | 说明 |
|------|---------|------|
| 飞书 Webhook 机器人 | `feishu` | 自定义机器人，支持 interactive/text 两种消息格式 |
| 飞书企业应用 | `feishu_app` | 企业自建应用，支持 user_id/open_id/union_id/email/chat_id |
| 企业微信群机器人 | `wework_robot` | 群 Webhook 机器人，支持 text/markdown |
| 企业微信企业应用 | `wework_agent` | 企业应用消息推送 |
| 钉钉群机器人 | `dingtalk_group_robot` | 群自定义机器人，支持加签验证 |
| 钉钉企业机器人 | `dingtalk_inner_robot` | 企业内机器人工作通知 |
| 通用 Webhook | `webhook` | 支持 GET/POST/PUT/PATCH，自定义 headers、签名、Basic Auth |
| URL Scheme | `url_scheme` | 拼接 URL 模板后发起 GET 请求 |
| 电子邮件 | `email` | SMTP 发送，内置常见邮箱预设 |
| Bark 推送 | `bark` | iOS 推送通知，支持加密、分组、图标 |
| Gotify 推送 | `gotify` | 自建推送服务，支持消息优先级 |
| Socket | `socket` | 支持 TCP/UDP/MQTT 协议推送 |
| Telegram | `telegram` | Telegram Bot，支持 HTML/MarkdownV2，可选代理 |

## 安装

```bash
pip install msgbus
```

## 快速开始

### Python API

```python
from msgbus import MsgBus
from msgbus.models.message import Message

bus = MsgBus()

# 发送飞书消息
result = bus.send("feishu", {
    "webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/xxx",
    "secret": "your-secret",
    "msg_type": "text",
}, Message(title="告警", content="CPU 使用率超过 90%"))

# 发送钉钉消息
result = bus.send("dingtalk_group_robot", {
    "token": "your-access-token",
    "secret": "your-secret",
    "msg_type": "markdown",
}, Message(title="告警", content="# CPU 告警\n使用率超过 90%"))

# 发送邮件
result = bus.send("email", {
    "from_email": "sender@qq.com",
    "password": "authorization-code",
    "to_emails": "receiver@example.com",
}, Message(title="测试邮件", content="这是一封测试邮件"))
```

### 多通道广播

```python
from msgbus import MsgBus

# 从配置文件加载
bus = MsgBus.load_config("config.json")

# 广播到所有通道
results = bus.send_all(Message(title="告警", content="服务器异常"))
```

配置文件格式：

```json
{
    "channels": {
        "my_feishu": {
            "type": "feishu",
            "webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/xxx",
            "secret": "your-secret"
        },
        "my_dingtalk": {
            "type": "dingtalk_group_robot",
            "token": "your-token",
            "secret": "your-secret"
        },
        "my_email": {
            "type": "email",
            "from_email": "sender@qq.com",
            "password": "authorization-code",
            "to_emails": "receiver@example.com"
        }
    }
}
```

### 命令行

```bash
# 查看所有通道类型
msgbus tutorial ls

# 添加一个通道（交互式）
msgbus channel add my_feishu

# 添加通道（直接 JSON）
msgbus channel add my_feishu --json '{"type":"feishu","webhook":"https://open.feishu.cn/open-apis/bot/v2/hook/xxx","secret":"your-secret"}'

# 发送消息到已保存的通道
msgbus send my_feishu --title "告警" --content "CPU 使用率超过 90%" --from "monitor"

# 同时广播到多个通道
msgbus send my_feishu my_email my_dingtalk --title "告警" --content "服务器异常" --from "monitor"

# 启动 TUI（通道 / 历史 / 配置 一体化）
msgbus tui

# 查看发送历史
msgbus history
```

用户数据目录：`~/.suscli/msgbus/`（包含 `config.json`、`channels.json`、`history.json`、`logs/`，可通过 `msgbus config set storage=sqlite` 切换到 SQLite）。

## 通道配置详情

### 飞书 Webhook 机器人 (`feishu`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `webhook` | ✓ | | Webhook 地址 |
| `secret` | | | 签名密钥 |
| `msg_type` | | `interactive` | `interactive`（卡片）或 `text` |
| `title_template` | | | 标题模板 |
| `message_card` | | | 自定义卡片 JSON |

### 飞书企业应用 (`feishu_app`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `app_id` | ✓ | | 应用 ID |
| `app_secret` | ✓ | | 应用 Secret |
| `receive_id` | ✓ | | 接收者 ID |
| `receive_id_type` | | `user_id` | `user_id`/`open_id`/`union_id`/`email`/`chat_id` |
| `msg_type` | | `interactive` | `interactive` 或 `text` |
| `title_template` | | | 标题模板 |
| `message_card` | | | 自定义卡片 JSON |

### 企业微信群机器人 (`wework_robot`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `webhook` | ✓ | | Webhook 地址 |
| `msg_type` | | `text` | `text` 或 `markdown` |
| `at_all` | | `false` | 是否 @all |
| `at_user_ids` | | | @ 的用户 ID（逗号分隔） |
| `at_mobiles` | | | @ 的手机号（逗号分隔） |

### 企业微信企业应用 (`wework_agent`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `corp_id` | ✓ | | 企业 ID |
| `agent_id` | ✓ | | 应用 AgentId |
| `secret` | ✓ | | 应用 Secret |
| `to_user` | | `@all` | 接收用户 |
| `to_party` | | | 接收部门 |
| `to_tag` | | | 接收标签 |
| `custom_api` | | `https://qyapi.weixin.qq.com` | 自定义 API 地址 |

### 钉钉群机器人 (`dingtalk_group_robot`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `token` | ✓ | | access_token 或完整 webhook URL |
| `secret` | | | 加签密钥 |
| `msg_type` | | `text` | `text` 或 `markdown` |
| `title_template` | | | 标题模板（markdown 模式） |
| `at_all` | | `false` | 是否 @all |
| `at_mobiles` | | | @ 手机号（逗号分隔） |
| `at_dingtalk_ids` | | | @ 用户 ID（逗号分隔） |

### 钉钉企业机器人 (`dingtalk_inner_robot`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `app_key` | ✓ | | 应用 AppKey |
| `app_secret` | ✓ | | 应用 AppSecret |
| `agent_id` | ✓ | | 应用 AgentId |
| `user_ids` | ✓ | | 接收用户 ID（逗号/竖线分隔） |
| `msg_key` | | `sampleText` | `sampleText` 或 `sampleMarkdown` |
| `title_template` | | | 标题模板 |

### 通用 Webhook (`webhook`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `url` | ✓ | | 请求地址 |
| `method` | | `POST` | `GET`/`POST`/`PUT`/`PATCH` |
| `secret` | | | HmacSHA256 签名密钥 |
| `body_template` | | | 请求体模板 |
| `headers` | | `{}` | 自定义 headers |
| `response_match` | | | 响应匹配字符串 |
| `timeout` | | `10` | 超时秒数 |

### URL Scheme (`url_scheme`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `url_template` | ✓ | | URL 模板，支持 `[from]`、`[content]`、`[timestamp]` 等占位符 |

### 电子邮件 (`email`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `host` | ✓* | | SMTP 地址（可通过 from_email 自动识别） |
| `port` | ✓* | `465` | SMTP 端口 |
| `from_email` | ✓ | | 发件邮箱 |
| `password` | ✓ | | 授权码 |
| `to_emails` | ✓ | | 收件邮箱（逗号分隔） |
| `nickname` | | | 发件人昵称 |
| `use_ssl` | | `true` | 使用 SSL |
| `start_tls` | | `false` | 使用 STARTTLS |
| `title_template` | | | 主题模板 |

自动识别的邮箱：`@qq.com`、`@foxmail.com`、`@gmail.com`、`@163.com`、`@126.com`、`@yeah.net`、`@sina.com`、`@sina.cn`、`@139.com`、`@189.cn`、`@icloud.com`、`@exmail.qq.com`

### Bark 推送 (`bark`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `server` | ✓ | | Bark 服务器地址（如 `https://api.day.app/xxxxx`） |
| `group` | | | 分组名称 |
| `icon` | | | 消息图标 URL |
| `sound` | | | 提示音名称 |
| `badge` | | | 角标数字 |
| `url` | | | 消息链接模板 |
| `level` | | `active` | 通知级别：`active`/`timeSensitive`/`passive` |
| `call` | | | 持续提醒 |
| `title_template` | | | 标题模板 |
| `auto_copy` | | | 自动复制内容模板（留空则自动提取验证码） |
| `transformation` | | | 加密算法（如 `AES/CBC/PKCS5Padding`） |
| `key` | | | 加密密钥 |
| `iv` | | | 加密初始向量 |

支持 URL 中嵌入 Basic Auth：`https://user:pass@api.day.app/key`

### Gotify 推送 (`gotify`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `server` | ✓ | | Gotify 地址（如 `https://gotify.example.com/message?token=xxxxx`） |
| `priority` | | | 消息优先级 |
| `title_template` | | | 标题模板 |

支持 URL 中嵌入 Basic Auth：`https://user:pass@gotify.example.com/message?token=xxxxx`

### Socket (`socket`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `method` | | `MQTT` | `TCP`/`UDP`/`MQTT` |
| `address` | ✓ | | 服务器地址 |
| `port` | ✓ | | 端口号 |
| `msg_template` | | | 消息模板，支持 `[from]`、`[content]`、`[msg]`、`[timestamp]`、`[sign]` 占位符 |
| `secret` | | | HmacSHA256 签名密钥 |
| `response` | | | 成功应答关键字 |
| `timeout` | | `10` | 超时秒数 |

MQTT 专属参数：

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `username` | | | MQTT 用户名 |
| `password` | | | MQTT 密码 |
| `out_message_topic` | ✓ | | 发送主题 |
| `in_message_topic` | | | 接收响应主题 |
| `client_id` | | | 客户端 ID（留空则随机） |
| `qos` | | `0` | QoS 级别：`0`/`1`/`2` |
| `retained` | | `false` | 是否保留消息 |
| `uri_type` | | `tcp` | 通信方式：`tcp`/`ssl` |
| `path` | | | WebSocket 路径 |

> MQTT 模式需要安装 `paho-mqtt`：`pip install paho-mqtt`

### Telegram Bot (`telegram`)

| 参数 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `api_token` | ✓ | | Bot Token 或完整 API 地址 |
| `chat_id` | ✓ | | 接收消息的 Chat ID |
| `method` | | `POST` | `GET` 或 `POST` |
| `parse_mode` | | `HTML` | `TEXT` / `HTML` / `MarkdownV2`（`TEXT` 表示纯文本，不传 parse_mode） |
| `message_thread_id` | | | 话题消息线程 ID（超级群组话题） |
| `proxy_host` | | | 代理地址（可选） |
| `proxy_port` | | | 代理端口（可选） |
| `proxy_type` | | `http` | `http` / `socks5` |
| `proxy_username` | | | 代理用户名 |
| `proxy_password` | | | 代理密码 |

## License

MIT
