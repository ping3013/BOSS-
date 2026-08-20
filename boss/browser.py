"""浏览器管理与登录会话保持（模块一）。

使用 Playwright 持久化浏览器上下文（user_data_dir），
首次手动扫码登录后，登录态（Cookie + localStorage）落盘保存，
后续运行免扫码直接进入；登录态失效时弹出窗口等待人工扫码。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import BrowserContext, Page, sync_playwright

from .anti_detect import ANTI_DETECT_ARGS, ANTI_DETECT_JS, human_delay
from .config import AppConfig

LOGIN_URL = "https://www.zhipin.com/web/user/?ka=header-login"

# 已登录判定：header 头像元素（登录后才会显示）
_LOGGED_IN_SELECTORS = [
    "a[href*='geek/recommend'] img",  # 头像/推荐入口图标
    ".nav-figure",
]
_LOGGED_OUT_SELECTOR = ".header-login-btn"

_CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
]


def find_chrome() -> str | None:
    """查找系统安装的 Google Chrome 路径。"""
    for p in _CHROME_CANDIDATES:
        if Path(p).exists():
            return p
    return None


def launch_debug_chrome(cfg: AppConfig) -> bool:
    """以调试端口启动系统 Chrome，供 CDP 模式连接，并打开登录页。"""
    chrome = find_chrome()
    if not chrome:
        print("[CHROME] 未找到 Google Chrome，请先安装。")
        return False

    user_data_dir = Path(cfg.browser.user_data_dir).resolve()
    user_data_dir.mkdir(parents=True, exist_ok=True)
    port = cfg.browser.cdp_port

    args = [
        chrome,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={user_data_dir}",
        "--remote-allow-origins=*",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-gpu",
        LOGIN_URL,
    ]
    try:
        subprocess.Popen(args)
    except Exception as exc:
        print(f"[CHROME] 启动失败: {exc}")
        return False

    print(f"[CHROME] 已启动 Chrome（调试端口 {port}），并打开登录页。")
    print("[CHROME] 请在打开的浏览器中用 BOSS 直聘 APP 扫码登录。")
    print("[CHROME] 登录后保持该窗口开启，再运行 apply / reply 等命令。")
    return True


def cleanup_stale_browser(user_data_dir: str | Path) -> None:
    """结束占用 user_data_dir 的残留 Chromium 进程，避免 profile 锁导致空白页。

    残留进程通常来自上次未正常退出的运行，会锁住用户数据目录，
    使新的浏览器实例启动后立即关闭（页面停在 about:blank）。
    """
    if sys.platform != "win32":
        return
    udd = str(Path(user_data_dir).resolve())
    script = (
        "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
        f"Where-Object {{ $_.CommandLine -and $_.CommandLine.Contains('{udd}') }} | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            timeout=30,
            capture_output=True,
        )
    except Exception as exc:
        print(f"  [清理] 结束残留浏览器进程失败: {exc}")


def _has_auth_cookies(context) -> bool:
    """通过 BOSS 直聘的登录 cookie 判断是否已登录（不依赖页面 DOM，最可靠）。

    `t`/`zp_at`/`wt2`/`__zp_stoken__` 为登录后才会写入的凭证。
    """
    auth_names = ("t", "zp_at", "wt2", "__zp_stoken__", "bst")
    try:
        cookies = context.cookies("https://www.zhipin.com/")
    except Exception:
        return False
    return any(c.get("name") in auth_names for c in cookies)


def is_logged_in(page: Page) -> bool:
    """检测当前页面是否已登录（优先 cookie，其次 header 头像可见）。"""
    # 优先用登录凭证 cookie 判断，避免页面未加载完导致误判为未登录
    try:
        if _has_auth_cookies(page.context):
            return True
    except Exception:
        pass
    for sel in _LOGGED_IN_SELECTORS:
        try:
            if page.locator(sel).first.is_visible():
                return True
        except Exception:
            continue
    # 未登录：登录按钮可见
    try:
        if page.locator(_LOGGED_OUT_SELECTOR).first.is_visible():
            return False
    except Exception:
        pass
    return False


def is_security_check(page: Page) -> bool:
    """检测当前是否处于安全验证页（滑块/拼图）。"""
    try:
        url = page.url or ""
        if "security_check" in url or "security-check" in url:
            return True
    except Exception:
        pass
    for sel in (
        "[class*='geetest']",
        "[class*='captcha']",
        "[class*='security-check']",
        "[class*='verify']",
    ):
        try:
            if page.locator(sel).first.is_visible():
                return True
        except Exception:
            continue
    return False


def wait_security_check(page: Page, timeout: int = 300) -> bool:
    """等待用户手动完成安全验证（滑块/拼图），通过返回 True。"""
    if not is_security_check(page):
        return True
    print("[SECURITY] 检测到安全验证，请在浏览器窗口中手动完成滑块/拼图验证...")
    interval = 3
    elapsed = 0
    while elapsed < timeout:
        time.sleep(interval)
        elapsed += interval
        if not is_security_check(page):
            print("[SECURITY] 验证通过，继续。")
            return True
    print("[SECURITY] 验证等待超时。")
    return False


def _reveal_qrcode(page: Page) -> bool:
    """尝试点击微信扫码登录按钮，露出二维码。"""
    selectors = [
        ".wx-login-btn",
        ".scan-login",
        "[class*='qr']",
        "[class*='scan']",
    ]
    for sel in selectors:
        loc = page.locator(sel).first
        try:
            if loc.is_visible():
                loc.click(delay=300)
                return True
        except Exception:
            continue
    return False


def _wait_until_logged_in(page: Page, cfg: AppConfig) -> bool:
    """轮询等待登录成功，返回是否登录。"""
    interval = max(1, cfg.login.check_interval)
    elapsed = 0
    while elapsed < cfg.login.wait_timeout:
        if is_logged_in(page):
            return True
        time.sleep(interval)
        elapsed += interval
        remaining = cfg.login.wait_timeout - elapsed
        if elapsed % 10 == 0:
            print(f"  [等待扫码] 剩余约 {remaining} 秒...")
    return False


def _wait_for_cdp(port: int, timeout: int = 30) -> bool:
    """等待 Chrome 调试端口就绪。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2)
            return True
        except Exception:
            time.sleep(1)
    return False


@contextmanager
def open_browser(cfg: AppConfig, headless: bool | None = None):
    """打开浏览器，退出时自动关闭（CDP 模式仅断开连接）。

    CDP 模式下若 Chrome 未启动，会自动启动并等待就绪。
    """
    if cfg.browser.mode == "cdp":
        cdp_url = f"http://127.0.0.1:{cfg.browser.cdp_port}"
        with sync_playwright() as p:
            browser = None
            for attempt in range(2):
                try:
                    browser = p.chromium.connect_over_cdp(cdp_url)
                    break
                except Exception:
                    if attempt == 0:
                        print("[浏览器] 未检测到 Chrome，自动启动...")
                        launch_debug_chrome(cfg)
                        if not _wait_for_cdp(cfg.browser.cdp_port):
                            break
            if browser is None:
                raise RuntimeError(
                    f"无法连接 Chrome（端口 {cfg.browser.cdp_port}）。"
                    "请手动运行: python main.py chrome 启动浏览器并完成扫码登录。"
                )
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = context.pages[0] if context.pages else context.new_page()
            try:
                yield context, page
            finally:
                browser.close()  # CDP 断开连接，不关闭浏览器
        return

    user_data_dir = Path(cfg.browser.user_data_dir).resolve()
    user_data_dir.mkdir(parents=True, exist_ok=True)
    _headless = cfg.browser.headless if headless is None else headless

    cleanup_stale_browser(user_data_dir)

    channel = cfg.browser.channel
    if channel in ("", "chromium", "default", "bundled"):
        channel = None

    with sync_playwright() as p:
        try:
            context: BrowserContext = p.chromium.launch_persistent_context(
                user_data_dir=str(user_data_dir),
                headless=_headless,
                channel=channel,
                args=ANTI_DETECT_ARGS,
                viewport={"width": 1280, "height": 800},
            )
        except Exception as exc:
            raise RuntimeError(
                "浏览器启动失败：可能存在残留 Chromium 进程占用 user_data 目录，"
                "或系统未安装 Google Chrome（可在 config.yaml 将 browser.channel 改为 chromium）。"
                f"原始错误: {exc}"
            ) from exc
        context.add_init_script(ANTI_DETECT_JS)
        page = context.pages[0] if context.pages else context.new_page()
        page.set_default_timeout(15000)
        page.set_default_navigation_timeout(30000)
        try:
            yield context, page
        finally:
            context.close()


def _dump_diagnostic(page: Page, tag: str = "diag") -> None:
    """打印当前页面状态并截图，用于排查空白页问题。"""
    try:
        url = page.url
        title = page.title()
        print(f"  [诊断] URL: {url}")
        print(f"  [诊断] 标题: {title!r}")
        path = f"{tag}.png"
        page.screenshot(path=path)
        print(f"  [诊断] 已截图: {path}")
    except Exception as exc:
        print(f"  [诊断] 无法读取页面: {exc}")


def _page_has_content(page: Page) -> bool:
    """判断页面是否加载了真实内容（反爬/限流会返回约 39 字节的空文档）。"""
    try:
        html_len = page.evaluate("document.documentElement.outerHTML.length")
        return html_len > 500
    except Exception:
        return False


def _goto(page: Page, url: str, retries: int = 3) -> bool:
    """带重试与诊断的页面导航，失败返回 False。"""
    for i in range(1, retries + 1):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_load_state("load", timeout=15000)
        except Exception as exc:
            print(f"  [导航] 第 {i} 次失败: {exc}")
            _dump_diagnostic(page, tag=f"nav_fail_{i}")
            human_delay(1, 2)
            continue
        try:
            if page.url and page.url != "about:blank" and _page_has_content(page):
                return True
        except Exception:
            pass
        print(f"  [导航] 第 {i} 次返回空页面（疑似被限流），稍后重试...")
        human_delay(2, 4)
    return False


def navigate(page: Page, url: str, cfg: AppConfig, timeout: int = 300) -> bool:
    """导航到目标页，自动处理空页重试与安全验证。

    安全验证（滑块/拼图）需要人工在浏览器窗口完成，通过后自动重新导航。
    """
    for attempt in range(1, 4):
        if not _goto(page, url):
            if is_security_check(page):
                print("[导航] 命中安全验证，请在浏览器窗口中手动完成验证...")
                if wait_security_check(page, timeout):
                    continue
            return False
        if is_security_check(page):
            print("[导航] 命中安全验证，请在浏览器窗口中手动完成验证...")
            if wait_security_check(page, timeout):
                continue
            return False
        return True
    return False


def ensure_login(cfg: AppConfig, page: Page) -> bool:
    """确保当前上下文已登录，未登录时等待人工扫码。"""
    # 优先检查登录凭证 cookie，避免不必要的跳转（登录页会自动重定向导致误判）
    try:
        if _has_auth_cookies(page.context):
            print("[LOGIN_OK] 检测到已登录，会话保持有效。")
            return True
    except Exception:
        pass

    if not _goto(page, LOGIN_URL):
        print("[LOGIN_FAIL] 无法打开登录页（可能网络不通、被代理拦截或触发风控）。")
        _dump_diagnostic(page, tag="blank_page")
        return False

    human_delay(1, 2)

    if is_logged_in(page):
        print("[LOGIN_OK] 检测到已登录，会话保持有效。")
        return True

    print("[LOGIN_NEEDED] 未检测到登录状态，请在浏览器窗口中完成扫码。")
    _reveal_qrcode(page)

    if _wait_until_logged_in(page, cfg):
        print("[LOGIN_OK] 登录成功，会话已持久化保存。")
        return True

    print("[LOGIN_FAIL] 扫码超时，未检测到登录。")
    return False


def login_once(cfg: AppConfig) -> bool:
    """CLI 登录子命令入口：启动浏览器并完成登录。"""
    with open_browser(cfg, headless=False) as (context, page):
        return ensure_login(cfg, page)


def check_login_status(cfg: AppConfig) -> bool:
    """快速检查登录状态（不等待扫码）。"""
    with open_browser(cfg) as (context, page):
        # 优先直接读 cookie 判断，避免导航导致页面被重定向/关闭而误判
        if _has_auth_cookies(context):
            return True
        try:
            page.goto("https://www.zhipin.com/", wait_until="domcontentloaded", timeout=30000)
        except Exception:
            pass
        # 等待头像（已登录）或登录按钮（未登录）出现
        try:
            page.wait_for_selector(
                "a[href*='geek/recommend'] img, .header-login-btn",
                state="visible",
                timeout=10000,
            )
        except Exception:
            pass
        return is_logged_in(page)


if __name__ == "__main__":
    from .config import load_config

    ok = login_once(load_config())
    sys.exit(0 if ok else 1)
