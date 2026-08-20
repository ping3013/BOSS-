"""模块二：自动投递简历（API 版）。

职位列表通过 BOSS 搜索 API 获取（结构化 JSON，不受页面改版影响），
再逐个进入职位详情页点击「立即沟通」发送打招呼话术。
"""
from __future__ import annotations

from urllib.parse import quote_plus

from .anti_detect import click_delay, human_delay
from .browser import ensure_login, open_browser
from .config import AppConfig, city_code
from .runtime import runtime
from .storage import Storage

BASE_URL = "https://www.zhipin.com"
SEARCH_API = f"{BASE_URL}/wapi/zpgeek/search/joblist.json"

# 沟通按钮可能出现的文案
_COMMUNICATE_TEXTS = ["立即沟通", "立即开聊", "开始沟通", "继续沟通", "立即聊"]


def _fetch_jobs(context, cfg: AppConfig) -> list[dict]:
    """通过 BOSS 搜索 API 获取职位列表。"""
    params = {
        "query": cfg.search.keyword,
        "city": city_code(cfg.search.city),
        "page": 1,
        "pageSize": 30,
    }
    url = SEARCH_API + "?" + "&".join(
        f"{k}={quote_plus(str(v))}" for k, v in params.items()
    )
    try:
        resp = context.request.get(url)
        data = resp.json()
    except Exception as exc:
        print(f"[APPLY] API 请求失败: {exc}")
        return []

    jobs = data.get("zpData", {}).get("jobList", [])
    result = []
    for j in jobs:
        eid = j.get("encryptJobId", "")
        if not eid:
            continue
        result.append(
            {
                "job_id": eid,
                "url": f"/job_detail/{eid}.html",
                "securityId": j.get("securityId", ""),
                "lid": j.get("lid", ""),
                "title": j.get("jobName", ""),
                "company": j.get("brandName", ""),
                "salary": j.get("salaryDesc", ""),
                "area": (j.get("cityName", "") or "") + (j.get("areaDistrict", "") or ""),
            }
        )
    return result


def _is_blacklisted(cfg: AppConfig, company: str, title: str) -> bool:
    for kw in cfg.apply.blacklist:
        if kw and (kw in company or kw in title):
            return True
    return False


def _find_communicate_btn(page):
    """查找沟通按钮（多种文案 + 元素类型），自动等待。"""
    for text in _COMMUNICATE_TEXTS:
        for role in ("button", "link"):
            try:
                loc = page.get_by_role(role, name=text).first
                loc.wait_for(state="visible", timeout=5000)
                return loc
            except Exception:
                continue
    return None


def _try_apply(page, greeting: str) -> bool:
    """点击沟通按钮并发送打招呼话术。"""
    btn = _find_communicate_btn(page)
    if btn is None:
        return False
    try:
        btn.click(delay=click_delay())
    except Exception:
        return False

    # 等待输入框出现
    box = None
    for sel in (
        ".input-area textarea",
        ".input-area [contenteditable='true']",
        "[contenteditable='true']",
        "textarea",
    ):
        try:
            cand = page.locator(sel).first
            cand.wait_for(state="visible", timeout=8000)
            box = cand
            break
        except Exception:
            continue
    if box is None:
        return False

    try:
        box.click(delay=click_delay())
        if "contenteditable" in sel:
            box.type(greeting, delay=30)
        else:
            box.fill(greeting)
        human_delay(0.5, 1.5)

        send = None
        for s in (".send-message:not(.disable)", ".send-btn", "[class*='send']", ".chat-input button"):
            try:
                cand = page.locator(s).first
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


def run(cfg: AppConfig) -> None:
    storage = Storage()
    try:
        with open_browser(cfg) as (context, page):
            if not ensure_login(cfg, page):
                print("[APPLY] 登录失败，退出。")
                return

            jobs = _fetch_jobs(context, cfg)
            print(f"[APPLY] 通过 API 获取到 {len(jobs)} 个职位")

            done = 0
            for job in jobs:
                if runtime.is_stop_requested():
                    print("[APPLY] 收到停止指令，停止投递。")
                    break

                if storage.applied_count_today() >= cfg.apply.daily_limit:
                    print("[APPLY] 已达每日投递上限。")
                    break

                if storage.is_applied(job["job_id"]):
                    continue

                if _is_blacklisted(cfg, job["company"], job["title"]):
                    print(f"[SKIP] 命中黑名单: {job['company']} - {job['title']}")
                    continue

                print(
                    f"[APPLY] {job['company']} - {job['title']} "
                    f"({job['salary']} {job['area']})"
                )

                detail_url = BASE_URL + job["url"]
                if job["lid"]:
                    detail_url += f"?lid={job['lid']}"
                try:
                    page.goto(detail_url, wait_until="domcontentloaded", timeout=30000)
                except Exception as exc:
                    print(f"    [FAIL] 详情页打开失败: {exc}")
                    continue
                human_delay(1, 2)

                if _try_apply(page, cfg.apply.greeting):
                    storage.mark_applied(
                        job["job_id"],
                        job["company"],
                        job["title"],
                        job["url"],
                        job["salary"],
                    )
                    done += 1
                    print("    [OK] 已发送打招呼")
                else:
                    print("    [FAIL] 未找到沟通按钮（可能职位已下线或页面结构变化）")

                human_delay(cfg.apply.delay_min, cfg.apply.delay_max)

            print(f"[APPLY] 本次完成，成功投递 {done} 个。")
    finally:
        storage.close()
