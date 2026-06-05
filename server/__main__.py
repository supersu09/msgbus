"""Mock 消息服务器入口

用法:
    python -m server
    python -m server --http-port 9000 --tcp-port 9001 --udp-port 9002
"""
from server.app import main

if __name__ == "__main__":
    main()
