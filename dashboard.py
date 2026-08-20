"""投递记录仪表盘：本地启动一个网页，实时查看投递了哪些公司等信息。

用法::

    python dashboard.py            # 默认端口 8000
    python dashboard.py --port 8080
"""
from __future__ import annotations

import argparse
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from boss.storage import Storage

HOST = "127.0.0.1"
PORT = 8000

HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BOSS 直聘投递记录</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, "Microsoft YaHei", sans-serif; background: #f5f6f8; color: #222; padding: 24px; }
  h1 { font-size: 20px; margin-bottom: 16px; }
  .stats { display: flex; gap: 16px; margin-bottom: 20px; }
  .card { flex: 1; background: #fff; border-radius: 10px; padding: 18px 20px; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
  .card .num { font-size: 30px; font-weight: 700; color: #0a7; }
  .card .label { color: #888; font-size: 13px; margin-top: 4px; }
  .card .num.blue { color: #27a; }
  .card .num.orange { color: #e80; }
  table { width: 100%; border-collapse: collapse; background: #fff; border-radius: 10px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
  th, td { padding: 12px 14px; text-align: left; border-bottom: 1px solid #eee; font-size: 14px; }
  th { background: #fafafa; color: #666; font-weight: 600; }
  tr:hover td { background: #f9fbfd; }
  .empty { text-align: center; color: #aaa; padding: 40px 0; }
  a { color: #27a; text-decoration: none; }
  .bar { color: #aaa; font-size: 12px; margin-top: 12px; }
</style>
</head>
<body>
  <h1>BOSS 直聘 · 投递记录</h1>
  <div class="stats">
    <div class="card"><div class="num" id="total">-</div><div class="label">累计投递</div></div>
    <div class="card"><div class="num blue" id="today">-</div><div class="label">今日投递</div></div>
    <div class="card"><div class="num orange" id="replied">-</div><div class="label">已回复会话</div></div>
  </div>
  <table>
    <thead>
      <tr><th>#</th><th>公司</th><th>职位</th><th>薪资</th><th>投递时间</th><th>链接</th></tr>
    </thead>
    <tbody id="rows">
      <tr><td colspan="6" class="empty">加载中...</td></tr>
    </tbody>
  </table>
  <div class="bar">每 5 秒自动刷新 · 数据来源 data/records.db</div>

<script>
function esc(s){ return String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
async function refresh(){
  try {
    const r = await fetch('/api/data');
    const d = await r.json();
    document.getElementById('total').textContent = d.total;
    document.getElementById('today').textContent = d.today;
    document.getElementById('replied').textContent = d.replied;
    const tbody = document.getElementById('rows');
    if (!d.applications.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty">暂无投递记录，请先运行 apply</td></tr>';
      return;
    }
    tbody.innerHTML = d.applications.map((a, i) => {
      const full = a.url.startsWith('http') ? a.url : 'https://www.zhipin.com' + a.url;
      const link = a.url ? `<a href="${esc(full)}" target="_blank">查看</a>` : '-';
      return `<tr><td>${i + 1}</td><td>${esc(a.company)}</td><td>${esc(a.title)}</td><td>${esc(a.salary)}</td><td>${esc(a.applied_at)}</td><td>${link}</td></tr>`;
    }).join('');
  } catch(e) { /* 服务未就绪时忽略 */ }
}
refresh();
setInterval(refresh, 5000);
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    storage: Storage = None  # 由 main() 注入

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/data":
            data = self.storage.stats()
            data["applications"] = self.storage.list_applications()
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self._send(200, "application/json; charset=utf-8", body)
        elif path in ("/", "/index.html"):
            self._send(200, "text/html; charset=utf-8", HTML.encode("utf-8"))
        else:
            self._send(404, "text/plain; charset=utf-8", b"Not Found")

    def _send(self, code: int, ctype: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="投递记录仪表盘")
    parser.add_argument("--port", type=int, default=PORT, help=f"端口（默认 {PORT}）")
    parser.add_argument("--db", default="data/records.db", help="数据库路径")
    args = parser.parse_args()

    storage = Storage(args.db)
    Handler.storage = storage

    server = ThreadingHTTPServer((HOST, args.port), Handler)
    url = f"http://{HOST}:{args.port}"
    print(f"[仪表盘] 已启动 {url}，浏览器将自动打开。按 Ctrl+C 停止。")
    webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[仪表盘] 已停止。")
    finally:
        storage.close()
        server.server_close()


if __name__ == "__main__":
    main()
