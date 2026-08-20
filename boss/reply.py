"""模块三：自动回复消息。

业务流程：
1. 定时轮询聊天列表页（2~5 分钟一次）
2. 检测未读会话，进入对应会话
3. 提取 HR 最新消息，做关键词意图匹配：
   - 询问简历   -> 发送简历附件（无附件时发送文本）
   - 询问薪资   -> 回复预设薪资范围
   - 邀约面试   -> 确认时间 / 请求发邮件
   - 其他       -> 发送兜底话术（可后续接入大模型）
4. 记录已回复会话 ID，避免重复发送
"""
from __future__ import annotations

from pathlib import Path

from .anti_detect import click_delay, human_delay, type_delay
from .browser import ensure_login, open_browser, wait_security_check
from .config import AppConfig
from .runtime import runtime
from .storage import Storage

CHAT_URL = "https://www.zhipin.com/web/geek/chat"

# 会话列表项选择器（BOSS 前端改版时需微调）
_CONV_ITEM_SELECTORS = "[class*='chat-item'], [class*='conversation-item'], [class*='chat-list'] li"

# 未读标识：红点 / 数字角标
_UNREAD_SELECTORS = (
    "[class*='unread'], [class*='red-dot'], [class*='badge'], [class*='count'], [class*='dot']"
)

# 消息输入框（textarea 或 contenteditable）
_INPUT_SELECTORS = (
    ".chat-input textarea",
    ".chat-input [contenteditable='true']",
    "[contenteditable='true']",
    "textarea",
)

# 发送按钮
_SEND_SELECTORS = (".send-btn", ".op-send", "[class*='send']", ".chat-input button")


def classify(message: str, cfg: AppConfig) -> str:
    """按关键词匹配消息意图，返回 resume / salary / interview / fallback。"""
    kw = cfg.reply.keywords
    if any(k in message for k in kw.get("resume", [])):
        return "resume"
    if any(k in message for k in kw.get("salary", [])):
        return "salary"
    if any(k in message for k in kw.get("interview", [])):
        return "interview"
    return "fallback"


def compose_reply(intent: str, cfg: AppConfig) -> str:
    """根据意图生成回复文本，替换 {salary} 占位符。"""
    tpl = cfg.reply.templates.get(intent, cfg.reply.templates.get("fallback", ""))
    return tpl.replace("{salary}", cfg.reply.salary_expectation)


def _llm_reply(cfg: AppConfig, message: str) -> str | None:
    """用大模型生成兜底个性化回复，失败返回 None。"""
    from .llm import LLMError, chat

    system = (
        "你是求职者，正在 BOSS 直聘上回复 HR 的消息。"
        "回复要礼貌、简洁、专业，一般不超过 50 字，直接输出回复内容，不要任何解释。"
    )
    try:
        return chat(
            cfg.llm,
            [
                {"role": "system", "content": system},
                {"role": "user", "content": f"HR 的消息：{message}"},
            ],
        )
    except LLMError as exc:
        print(f"    [LLM] 生成失败，回退模板: {exc}")
        return None


def _generate_reply(cfg: AppConfig, message: str, intent: str) -> str:
    """生成回复：兜底意图且启用 LLM 时用大模型，否则用模板。"""
    if intent == "fallback" and cfg.llm.enabled and cfg.llm.api_key:
        generated = _llm_reply(cfg, message)
        if generated:
            return generated
    return compose_reply(intent, cfg)


def _scan_conversations(page) -> list[dict]:
    """扫描聊天列表，返回 [{index, text, unread}]。"""
    result = []
    items = page.locator(_CONV_ITEM_SELECTORS)
    count = items.count()
    for i in range(count):
        try:
            item = items.nth(i)
            if not item.is_visible():
                continue
            text = item.inner_text().strip()
            if not text or len(text) < 2:
                continue
            unread = False
            try:
                unread = item.locator(_UNREAD_SELECTORS).first.is_visible()
            except Exception:
                unread = False
            result.append({"index": i, "text": text[:120], "unread": unread})
        except Exception:
            continue
    return result


def _latest_hr_message(page) -> str:
    """提取当前会话中最新一条对方消息文本。"""
    selectors = (
        "[class*='message-item'] [class*='text']",
        "[class*='message'] [class*='content']",
        "[class*='msg-content']",
    )
    for sel in selectors:
        try:
            els = page.locator(sel)
            if els.count() > 0:
                return els.last.inner_text().strip()
        except Exception:
            continue
    return ""


def _send_message(page, text: str) -> bool:
    """在当前会话输入框填入文本并发送。"""
    box = None
    for sel in _INPUT_SELECTORS:
        try:
            cand = page.locator(sel).first
            if cand.is_visible():
                box = cand
                break
        except Exception:
            continue
    if box is None:
        return False

    try:
        box.click(delay=click_delay())
        if "contenteditable" in sel:
            page.keyboard.type(text, delay=type_delay())
        else:
            box.fill(text)
        human_delay(0.3, 0.8)

        send = None
        for sel in _SEND_SELECTORS:
            try:
                cand = page.locator(sel).first
                if cand.is_visible():
                    send = cand
                    break
            except Exception:
                continue
        if send is not None:
            send.click(delay=click_delay())
        else:
            page.keyboard.press("Enter")
        return True
    except Exception as exc:
        print(f"    发送失败: {exc}")
        return False


def _send_resume(page, cfg: AppConfig) -> bool:
    """尝试发送简历附件，失败则降级为发送文本。"""
    resume = Path(cfg.reply.resume_attachment)
    if resume.exists():
        try:
            file_input = page.locator("input[type='file']").first
            if file_input.count() > 0:
                file_input.set_input_files(str(resume.resolve()))
                human_delay(1, 2)
                send = None
                for sel in _SEND_SELECTORS:
                    try:
                        cand = page.locator(sel).first
                        if cand.is_visible():
                            send = cand
                            break
                    except Exception:
                        continue
                if send is not None:
                    send.click(delay=click_delay())
                    return True
        except Exception as exc:
            print(f"    附件上传失败: {exc}")
    return _send_message(page, compose_reply("resume", cfg))


def _poll_once(page, cfg: AppConfig, storage: Storage) -> None:
    page.goto(CHAT_URL, wait_until="domcontentloaded", timeout=30000)
    if not wait_security_check(page):
        print("[REPLY] 安全验证未通过，本轮跳过。")
        return
    human_delay(2, 4)

    conversations = _scan_conversations(page)
    unread = [c for c in conversations if c["unread"]]
    print(f"[REPLY] 会话 {len(conversations)} 个，未读 {len(unread)} 个")

    for conv in unread:
        cid = conv["text"]
        if storage.is_replied(cid):
            continue

        try:
            page.locator(_CONV_ITEM_SELECTORS).nth(conv["index"]).click(delay=click_delay())
        except Exception:
            continue
        human_delay(1, 2)

        message = _latest_hr_message(page)
        intent = classify(message, cfg)
        print(f"[REPLY] 未读会话: {conv['text'][:30]}... 意图 [{intent}]")

        if intent == "resume":
            ok = _send_resume(page, cfg)
        else:
            ok = _send_message(page, _generate_reply(cfg, message, intent))

        if ok:
            storage.mark_replied(cid)
            print(f"    [OK] 已回复")
        human_delay(3, 6)


def run(cfg: AppConfig) -> None:
    storage = Storage()
    try:
        with open_browser(cfg) as (context, page):
            if not ensure_login(cfg, page):
                print("[REPLY] 登录失败，退出。")
                return

            interval = max(10, cfg.reply.poll_interval)
            print(f"[REPLY] 开始轮询，间隔 {interval}s。")
            while not runtime.is_stop_requested():
                try:
                    _poll_once(page, cfg, storage)
                except Exception as exc:
                    print(f"[REPLY] 本轮异常: {exc}")
                human_delay(interval, interval + 10)
            print("[REPLY] 收到停止指令，停止轮询。")
    except KeyboardInterrupt:
        print("\n[REPLY] 已停止。")
    finally:
        storage.close()
