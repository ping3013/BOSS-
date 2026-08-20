"""反检测与随机延时工具。

风控对抗核心是随机抖动：固定间隔（哪怕隔得久）是机器指纹。
所有延时采用 base + uniform(0, jitter) 方式，节奏不可预测才像人。
"""
from __future__ import annotations

import random
import time

# 启动参数：隐藏 navigator.webdriver 等自动化标识
ANTI_DETECT_ARGS = [
    "--disable-blink-features=AutomationControlled",
]

# 注入脚本：伪造浏览器指纹，隐藏 Playwright 自动化特征。
# 在 context.add_init_script 中注入，页面加载前生效。
ANTI_DETECT_JS = """
// 隐藏 webdriver 标记
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
try { delete Object.getPrototypeOf(navigator).webdriver; } catch(e) {}

// 语言
Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh', 'en']});

// 硬件（桌面端典型值）
Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => 8});
Object.defineProperty(navigator, 'deviceMemory', {get: () => 8});
Object.defineProperty(navigator, 'maxTouchPoints', {get: () => 0});

// 时区
if (Intl && Intl.DateTimeFormat) {
    const origResolved = Intl.DateTimeFormat.prototype.resolvedOptions;
    Intl.DateTimeFormat.prototype.resolvedOptions = function() {
        const r = origResolved.call(this);
        r.timeZone = 'Asia/Shanghai';
        return r;
    };
}

// 权限通知
if (window.Permissions) {
    const orig = window.Permissions.prototype.query;
    window.Permissions.prototype.query = function(d) {
        if (d.name === 'notifications') return Promise.resolve({state: 'prompt'});
        return orig.call(this, d);
    };
}

// navigator.connection
try {
    Object.defineProperty(navigator, 'connection', {
        get: () => ({effectiveType: '4g', rtt: 50, downlink: 10, saveData: false})
    });
} catch(e) {}
"""


def human_delay(min_s: float = 1.0, max_s: float = 3.0) -> None:
    """随机等待 min_s ~ max_s 秒。"""
    time.sleep(random.uniform(min_s, max_s))


def jitter(base: float, ratio: float = 0.5) -> float:
    """返回 base + uniform(0, base*ratio) 秒，用于延时。"""
    return base + random.uniform(0, base * ratio)


def sleep_with_jitter(base: float, ratio: float = 0.5) -> None:
    """带随机抖动的 sleep。"""
    time.sleep(jitter(base, ratio))


def click_delay() -> int:
    """Playwright locator.click(delay=...) 的随机毫秒数，模拟人类点击节奏。"""
    return random.randint(32, 512)


def type_delay() -> int:
    """键盘输入的随机按键间隔（毫秒），模拟人工打字。"""
    return random.randint(30, 90)
