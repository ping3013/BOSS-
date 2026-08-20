"""BOSS 直聘控制面板：网页控制台，一键启动/停止投递与回复，实时查看日志、投递记录、编辑配置。

用法::

    python control_panel.py            # 默认端口 8000
    python control_panel.py --port 8080
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import yaml

from boss.runtime import runtime
from boss.storage import Storage

HOST = "127.0.0.1"
PORT = 8000
CONFIG_PATH = "config.yaml"

HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BOSS 直聘控制面板</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, "Microsoft YaHei", sans-serif; background: #f0f2f5; color: #222; padding: 20px; }
  header { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
  h1 { font-size: 20px; }
  .badge { padding: 3px 12px; border-radius: 20px; font-size: 13px; background: #ddd; color: #666; }
  .badge.run { background: #e6f7ef; color: #0a7; }
  .badge.stop { background: #fff0e6; color: #e80; }
  .controls { display: flex; gap: 10px; margin-bottom: 16px; flex-wrap: wrap; }
  button { border: none; border-radius: 8px; padding: 10px 18px; font-size: 14px; cursor: pointer; color: #fff; }
  button:disabled { opacity: .4; cursor: not-allowed; }
  .btn-apply { background: #0a7; }
  .btn-reply { background: #27a; }
  .btn-stop { background: #e53935; }
  .btn-refresh { background: #888; }
  .cards { display: flex; gap: 12px; margin-bottom: 16px; }
  .card { flex: 1; background: #fff; border-radius: 10px; padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
  .card b { font-size: 26px; }
  .card .l { color: #888; font-size: 13px; display: block; margin-top: 2px; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .panel { background: #fff; border-radius: 10px; padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
  .panel h2 { font-size: 15px; margin-bottom: 10px; }
  pre.log { background: #1e1e1e; color: #d4d4d4; font-size: 12px; line-height: 1.5; padding: 12px; border-radius: 8px;
            height: 300px; overflow: auto; white-space: pre-wrap; word-break: break-all; }
  table { width: 100%; border-collapse: collapse; }
  th, td { padding: 8px 10px; text-align: left; border-bottom: 1px solid #eee; font-size: 13px; }
  th { background: #fafafa; color: #666; }
  .scroll { max-height: 300px; overflow: auto; }
  label { display: block; font-size: 13px; color: #555; margin: 8px 0 3px; }
  input, select, textarea { width: 100%; padding: 8px; border: 1px solid #ddd; border-radius: 6px; font-size: 13px; }
  .row { display: flex; gap: 10px; }
  .row > div { flex: 1; }
  .savebar { margin-top: 12px; }
  .empty { color: #aaa; text-align: center; padding: 30px 0; }
</style>
</head>
<body>
  <header>
    <h1>BOSS 直聘控制面板</h1>
    <span class="badge" id="badge">空闲</span>
    <span class="badge" id="loginBadge">登录状态未知</span>
  </header>

  <div class="controls">
    <button class="btn-refresh" onclick="launchChrome()">🌐 启动浏览器并扫码登录</button>
    <button class="btn-refresh" onclick="checkLogin()">🔍 检查登录状态</button>
    <button class="btn-apply" id="btnApply" onclick="start('apply')">▶ 启动投递</button>
    <button class="btn-reply" id="btnReply" onclick="start('reply')">▶ 启动回复</button>
    <button class="btn-stop" id="btnStop" onclick="stop()" disabled>■ 停止</button>
    <button class="btn-refresh" onclick="saveCfg()">💾 保存配置</button>
  </div>

  <div class="cards">
    <div class="card"><b id="today">-</b><span class="l">今日投递</span></div>
    <div class="card"><b id="total">-</b><span class="l">累计投递</span></div>
    <div class="card"><b id="replied">-</b><span class="l">已回复会话</span></div>
  </div>

  <div class="grid">
    <div class="panel">
      <h2>运行日志</h2>
      <pre class="log" id="log">等待任务...</pre>
    </div>
    <div class="panel">
      <h2>投递记录</h2>
      <div class="scroll">
        <table><thead><tr><th>公司</th><th>职位</th><th>薪资</th><th>时间</th></tr></thead>
        <tbody id="rows"><tr><td colspan="4" class="empty">暂无</td></tr></tbody></table>
      </div>
    </div>
    <div class="panel" style="grid-column: 1 / -1;">
      <h2>配置</h2>
      <div class="row">
        <div><label>搜索关键词</label><input id="c_search.keyword"></div>
        <div><label>城市</label><input id="c_search.city" placeholder="全国"></div>
      </div>
      <div class="row">
        <div><label>薪资</label><select id="c_search.salary">
          <option>3K以下</option><option>3-5K</option><option>5-10K</option>
          <option>10-20K</option><option>20-50K</option><option>50K以上</option></select></div>
        <div><label>经验</label><select id="c_search.experience">
          <option>经验不限</option><option>应届生</option><option>1年以内</option>
          <option>1-3年</option><option>3-5年</option><option>5-10年</option><option>10年以上</option></select></div>
        <div><label>学历</label><select id="c_search.degree">
          <option>学历不限</option><option>大专</option><option>本科</option>
          <option>硕士</option><option>博士</option></select></div>
      </div>
      <div>
        <label>打招呼话术</label>
        <textarea id="c_apply.greeting" rows="2"></textarea>
      </div>
      <div class="row">
        <div><label>每日上限</label><input id="c_apply.daily_limit" type="number"></div>
        <div><label>延时下限(秒)</label><input id="c_apply.delay_min" type="number"></div>
        <div><label>延时上限(秒)</label><input id="c_apply.delay_max" type="number"></div>
      </div>
      <div>
        <label>公司黑名单（逗号分隔）</label>
        <textarea id="c_apply.blacklist" rows="2" placeholder="外包,培训,保险"></textarea>
      </div>
      <div class="row">
        <div><label>轮询间隔(秒)</label><input id="c_reply.poll_interval" type="number"></div>
        <div><label>期望薪资</label><input id="c_reply.salary_expectation"></div>
      </div>
      <div class="savebar"><button class="btn-apply" onclick="saveCfg()">💾 保存配置</button></div>
    </div>
  </div>

<script>
let status = {running:false, job:null};
async function refresh(){
  try {
    const s = await (await fetch('/api/status')).json();
    status = s;
    const badge = document.getElementById('badge');
    if (s.running) { badge.textContent = '运行中：' + (s.job==='apply'?'投递':'回复'); badge.className = 'badge run'; }
    else if (s.stopping) { badge.textContent = '停止中'; badge.className = 'badge stop'; }
    else { badge.textContent = '空闲'; badge.className = 'badge'; }
    document.getElementById('btnApply').disabled = s.running;
    document.getElementById('btnReply').disabled = s.running;
    document.getElementById('btnStop').disabled = !s.running;
    document.getElementById('today').textContent = s.today;
    document.getElementById('total').textContent = s.total;
    document.getElementById('replied').textContent = s.replied;
    const log = await (await fetch('/api/logs')).text();
    const pre = document.getElementById('log');
    pre.textContent = log || '等待任务...';
    pre.scrollTop = pre.scrollHeight;
    const recs = await (await fetch('/api/records')).json();
    const tbody = document.getElementById('rows');
    if (!recs.length) { tbody.innerHTML = '<tr><td colspan="4" class="empty">暂无</td></tr>'; }
    else tbody.innerHTML = recs.map(a => `<tr><td>${esc(a.company)}</td><td>${esc(a.title)}</td><td>${esc(a.salary)}</td><td>${esc(a.applied_at)}</td></tr>`).join('');
  } catch(e) {}
}
async function start(job){ await fetch('/api/start?job='+job); refresh(); }
async function stop(){ await fetch('/api/stop'); refresh(); }
async function launchChrome(){ await fetch('/api/chrome'); alert('浏览器已启动，请在弹出的 Chrome 窗口扫码登录'); refresh(); }
async function checkLogin(){
  const r = await (await fetch('/api/login-check')).json();
  const badge = document.getElementById('loginBadge');
  if (r.logged_in) { badge.textContent = '✅ 已登录'; badge.className = 'badge run'; }
  else { badge.textContent = '❌ 未登录'; badge.className = 'badge stop'; }
  alert(r.logged_in ? '✅ 已登录，可以开始投递/回复' : '❌ 未登录，请点「启动浏览器并扫码登录」');
}
async function saveCfg(){
  const fields = ['search.keyword','search.city','search.salary','search.experience','search.degree',
    'apply.greeting','apply.daily_limit','apply.delay_min','apply.delay_max','apply.blacklist',
    'reply.poll_interval','reply.salary_expectation'];
  const data = {};
  fields.forEach(f => { data[f] = document.getElementById('c_'+f).value; });
  await fetch('/api/config', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(data)});
  alert('配置已保存');
}
async function loadCfg(){
  const c = await (await fetch('/api/config')).json();
  ['search.keyword','search.city','search.salary','search.experience','search.degree',
   'apply.greeting','apply.daily_limit','apply.delay_min','apply.delay_max',
   'reply.poll_interval','reply.salary_expectation'].forEach(f => {
    const parts = f.split('.'); let v = c;
    parts.forEach(p => { v = v ? v[p] : undefined; });
    const el = document.getElementById('c_'+f);
    if (el && v !== undefined) el.value = v;
  });
  const bl = c.apply && c.apply.blacklist ? c.apply.blacklist : [];
  document.getElementById('c_apply.blacklist').value = Array.isArray(bl) ? bl.join(',') : bl;
}
function esc(s){ return String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
loadCfg();
refresh();
setInterval(refresh, 2000);
</script>
</body>
</html>
"""


def _read_config() -> dict:
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def _write_config(data: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def _set_nested(data: dict, key: str, value) -> None:
    parts = key.split(".")
    d = data
    for p in parts[:-1]:
        d = d.setdefault(p, {})
    d[parts[-1]] = value


def _start_job(name: str) -> dict:
    if name not in ("apply", "reply"):
        return {"ok": False, "msg": "未知任务"}
    if not runtime.start_job(name):
        return {"ok": False, "msg": "已有任务运行中"}
    if name == "apply":
        from boss.apply import run as fn
    else:
        from boss.reply import run as fn
    threading.Thread(target=_job_wrapper, args=(name, fn), daemon=True).start()
    return {"ok": True}


def _job_wrapper(name: str, fn) -> None:
    from boss.config import load_config

    cfg = load_config(CONFIG_PATH)
    runtime.log(f"===== 启动 {name} =====")
    try:
        fn(cfg)
    except Exception as exc:
        runtime.log(f"[{name}] 异常: {exc}")
    finally:
        runtime.log(f"===== {name} 结束 =====")
        runtime.finish_job()


class _Tee:
    def __init__(self, orig):
        self.orig = orig

    def write(self, s: str) -> None:
        try:
            self.orig.write(s)
            self.orig.flush()
        except Exception:
            pass
        runtime.append(s)

    def flush(self) -> None:
        try:
            self.orig.flush()
        except Exception:
            pass


class Handler(BaseHTTPRequestHandler):
    storage: Storage = None

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _text(self, text, code=200):
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        qs = urlparse(self.path).query
        if path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            body = HTML.encode("utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/status":
            self._json({**runtime.status(), **self.storage.stats()})
        elif path == "/api/logs":
            self._text(runtime.get_logs())
        elif path == "/api/records":
            self._json(self.storage.list_applications())
        elif path == "/api/config":
            self._json(_read_config())
        elif path == "/api/start":
            import urllib.parse
            params = urllib.parse.parse_qs(qs)
            self._json(_start_job(params.get("job", [""])[0]))
        elif path == "/api/chrome":
            from boss.browser import launch_debug_chrome
            from boss.config import load_config
            ok = launch_debug_chrome(load_config(CONFIG_PATH))
            self._json({"ok": ok})
        elif path == "/api/login-check":
            from boss.browser import check_login_status
            from boss.config import load_config
            ok = check_login_status(load_config(CONFIG_PATH))
            self._json({"logged_in": ok})
        elif path == "/api/stop":
            runtime.request_stop()
            self._json({"ok": True})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/config":
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}")
            cfg = _read_config()
            for key, value in data.items():
                if key == "apply.blacklist":
                    value = [x.strip() for x in str(value).replace("，", ",").split(",") if x.strip()]
                elif key in ("apply.daily_limit", "apply.delay_min", "apply.delay_max", "reply.poll_interval"):
                    try:
                        value = int(value)
                    except (TypeError, ValueError):
                        value = 0
                _set_nested(cfg, key, value)
            _write_config(cfg)
            self._json({"ok": True})
        else:
            self._json({"error": "not found"}, 404)

    def log_message(self, *args):
        pass


def main() -> None:
    global CONFIG_PATH
    parser = argparse.ArgumentParser(description="BOSS 直聘控制面板")
    parser.add_argument("--port", type=int, default=PORT, help=f"端口（默认 {PORT}）")
    parser.add_argument("--config", default=CONFIG_PATH, help="配置文件路径")
    args = parser.parse_args()

    CONFIG_PATH = args.config

    storage = Storage()
    Handler.storage = storage

    # 将 stdout 重定向到运行时日志，便于在面板查看（保留控制台输出）
    sys.stdout = _Tee(sys.stdout)

    server = ThreadingHTTPServer((HOST, args.port), Handler)
    url = f"http://{HOST}:{args.port}"
    print(f"[面板] 已启动 {url}，浏览器将自动打开。")
    webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[面板] 已停止。")
    finally:
        server.server_close()
        storage.close()


if __name__ == "__main__":
    main()
