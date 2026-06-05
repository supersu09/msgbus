# Repository Guidelines

## Project Structure & Module Organization

```
msgbus/
├── msgbus/                  # 源码包
│   ├── __init__.py          # 包入口，导出 MsgBus
│   ├── __main__.py          # python -m msgbus 入口
│   ├── dispatcher.py        # 消息调度器，统一入口路由到通道实现
│   ├── crypto.py            # 加密工具（Bark 等）
│   ├── logger.py            # 日志配置
│   ├── channels/            # 各消息通道实现
│   │   ├── base.py          # BaseChannel 抽象基类，子类实现 send()
│   │   ├── feishu.py        # 飞书 Webhook / 企业应用
│   │   ├── wework.py        # 企业微信群机器人 / 企业应用
│   │   ├── dingtalk.py      # 钉钉群机器人 / 企业机器人
│   │   ├── webhook.py       # 通用 Webhook
│   │   ├── email.py         # SMTP 邮件
│   │   ├── bark.py          # Bark 推送
│   │   ├── gotify.py        # Gotify 推送
│   │   ├── socket.py        # TCP/UDP/MQTT
│   │   ├── telegram.py      # Telegram
│   │   └── url_scheme.py    # URL Scheme
│   ├── models/              # 数据模型（dataclass）
│   │   ├── message.py       # Message 消息体
│   │   ├── result.py        # SendResult 发送结果
│   │   ├── channel_type.py  # ChannelType 枚举
│   │   ├── channel_config.py # ChannelConfig 配置
│   │   └── history.py       # HistoryRecord 发送记录
│   ├── storage/             # 持久化存储
│   │   ├── base.py          # Storage 抽象接口
│   │   ├── file.py          # JSON 文件存储
│   │   ├── sqlite.py        # SQLite 存储
│   │   └── migration.py     # 存储迁移
│   └── cli/                 # 命令行界面（Typer + Rich）
│       ├── app.py           # CLI 主入口 (msgbus 命令)
│       ├── channel.py       # 通道管理命令
│       ├── config.py        # 配置命令
│       ├── send_cmd.py      # 发送命令
│       ├── history.py       # 历史记录命令
│       ├── tutorial.py      # 教程命令
│       └── tui/             # Textual TUI 界面
├── tests/                   # 测试目录
│   ├── .test.config.json          # 集成测试配置（含真实密钥，已 gitignore）
│   ├── .test.config.example.json  # 集成测试配置模板（已提交，无敏感数据）
│   └── test_*.py                  # 各模块测试
├── server/                  # Mock 消息服务器（开发工具，用于本地验证 webhook/url_scheme/socket 通道）
│   ├── __init__.py
│   ├── __main__.py          # python -m server 入口
│   └── app.py               # 同时启动 HTTP/TCP/UDP/MQTT 回显
├── scripts/
│   └── build_release.py     # PyInstaller 打包脚本（产出 dist/msgbus + release/*.tar.gz）
├── msgbus.spec              # PyInstaller spec（与 scripts/build_release.py 配合）
├── pyproject.toml           # 项目配置、依赖、pytest 配置
└── requirements.txt         # 核心依赖（与 pyproject.toml 的 dependencies 保持一致）
```

新增消息通道时：在 `msgbus/channels/` 下新建文件，继承 `BaseChannel`，实现 `send()` 方法，然后在 `dispatcher.py` 的 `_CHANNEL_MAP` 和 `channels/__init__.py` 中注册。

## Build, Test, and Development Commands

```bash
# 安装（开发模式，推荐使用 conda 管理虚拟环境）
conda create -n msgbus python=3.10
conda activate msgbus
pip install -e ".[dev]"

# 运行全部测试
pytest

# 运行指定测试文件
pytest tests/test_channels.py -v

# 运行带覆盖率的测试
pytest --cov=msgbus

# 集成测试（需要配置 tests/.test.config.json 中的真实通道密钥）
pytest tests/test_channels.py -v -s -m integration

# 运行 CLI
msgbus --help

# 启动 mock 服务器（开发调试用：HTTP 8888 / TCP 8889 / UDP 8890）
python -m server

# 打包单文件可执行（产出 dist/msgbus，并归档到 release/）
python scripts/build_release.py
```

## 用户数据目录

CLI 运行时把所有用户数据写在 `~/.suscli/msgbus/`（路径在 `msgbus/cli/app.py` 的 `CONFIG_DIR` 硬编码）：

- `config.json` — CLI 配置（存储后端、日志级别等）
- `channels.json` / `history.json` — 文件存储后端数据（敏感字段已 Fernet 加密）
- `msgbus.db` — SQLite 存储后端数据（通过 `msgbus config set storage=sqlite` 切换）
- `logs/` — 按天轮转的日志文件（默认保留 7 天）
```

## Coding Style & Naming Conventions

- Python ≥ 3.10，使用 `from __future__ import annotations` 延迟类型求值
- 用 `dataclass` 定义模型和通道配置，用 `ClassVar[str]` 声明 `CHANNEL_NAME`
- 类型注解：使用 `Optional`、`dict`、`list` 等内置泛型（Python 3.10+ 风格）
- 日志：`logger = logging.getLogger(__name__)`，使用 `%s` 占位符而非 f-string
- 模块组织：一个通道一个文件，文件名与通道英文名一致（如 `feishu.py`、`dingtalk.py`）
- 错误处理：统一使用 `SendResult(success=False, ...)` 返回失败，不抛异常中断流程

## Testing Guidelines

- 框架：pytest + responses（HTTP mock）+ pytest-cov
- 文件命名：`test_<模块名>.py`，放在 `tests/` 目录
- 集成测试用 `@pytest.mark.integration` 标记，需真实配置且不带 `REPLACE_ME` 占位符才执行
- 单元测试 mock HTTP 请求，不依赖外部服务
- 测试配置 `tests/.test.config.json` 含真实密钥，已被 `.gitignore` 排除

## Commit & Pull Request Guidelines

- 提交信息使用中文，简明描述改动内容
- 每次提交聚焦单一改动（新通道、bugfix、重构等）
- PR 需说明：改动目的、涉及通道、是否破坏向后兼容
- 新增通道必须附带单元测试
