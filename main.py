# BOSS 直聘自动化求职工具

import argparse
import sys

from boss.browser import launch_debug_chrome, login_once
from boss.config import load_config


def main() -> int:
    parser = argparse.ArgumentParser(description="BOSS 直聘自动化求职工具")
    sub = parser.add_subparsers(dest="command")

    p_chrome = sub.add_parser("chrome", help="启动 Chrome 并扫码登录")
    p_chrome.add_argument("--config", default="config.yaml", help="配置文件路径")

    p_login = sub.add_parser("login", help="检查登录状态")
    p_login.add_argument("--config", default="config.yaml", help="配置文件路径")

    p_apply = sub.add_parser("apply", help="自动投递简历")
    p_apply.add_argument("--config", default="config.yaml", help="配置文件路径")

    p_reply = sub.add_parser("reply", help="自动回复消息")
    p_reply.add_argument("--config", default="config.yaml", help="配置文件路径")

    p_dash = sub.add_parser("dashboard", help="投递记录仪表盘")
    p_dash.add_argument("--port", type=int, default=8000, help="仪表盘端口")

    p_panel = sub.add_parser("panel", help="控制面板（网页版）")
    p_panel.add_argument("--port", type=int, default=8000, help="面板端口")

    args = parser.parse_args()
    command = args.command
    config_path = getattr(args, "config", "config.yaml")

    if command is None:
        # 直接运行（无参数）时启动控制面板
        from control_panel import main as panel_main

        panel_main()
        return 0

    cfg = load_config(config_path)

    if command == "chrome":
        return 0 if launch_debug_chrome(cfg) else 1
    if command == "login":
        return 0 if login_once(cfg) else 1
    if command == "apply":
        from boss.apply import run as apply_run

        apply_run(cfg)
        return 0
    if command == "reply":
        from boss.reply import run as reply_run

        reply_run(cfg)
        return 0
    if command == "dashboard":
        from dashboard import main as dashboard_main

        dashboard_main()
        return 0
    if command == "panel":
        from control_panel import main as panel_main

        panel_main()
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
