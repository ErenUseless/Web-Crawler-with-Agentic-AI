import html
import json
import sqlite3
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .crawler import CrawlerService
from .search_engine import SearchEngine
from .storage import init_db


def _render_home(
    *,
    crawl_running: bool,
    origin: str,
    max_depth: int,
    status: dict[str, int],
    recent: list[dict],
    query: str,
    results: list[dict],
) -> bytes:
    rows = []
    for item in results:
        title = html.escape(item.get("title") or "(no title)")
        url = html.escape(item.get("url") or "")
        score = f"{item.get('score', 0.0):.4f}"
        rows.append(
            f"<tr><td>{score}</td><td>{title}</td><td><a href='{url}'>{url}</a></td></tr>"
        )

    status_items = "".join(
        f"<li><strong>{html.escape(k)}</strong>: {v}</li>"
        for k, v in sorted(status.items())
    )
    table = "".join(rows) if rows else "<tr><td colspan='3'>No results</td></tr>"
    query_html = html.escape(query)
    origin_html = html.escape(origin)

    recent_rows = []
    for r in recent:
        r_url = html.escape(str(r.get("url", "")))
        r_status = html.escape(str(r.get("status", "")))
        r_depth = html.escape(str(r.get("depth", "")))
        recent_rows.append(
            f"<tr><td>{r_status}</td><td>{r_depth}</td><td><a href='{r_url}'>{r_url}</a></td></tr>"
        )
    recent_table = (
        "".join(recent_rows)
        if recent_rows
        else "<tr><td colspan='3'>No pages fetched yet</td></tr>"
    )

    page = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Crawler UI</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 24px; max-width: 1000px; }}
    h1 {{ margin-bottom: 6px; }}
    .muted {{ color: #666; margin-top: 0; }}
    form {{ margin: 16px 0; }}
    input[type='text'] {{ width: 520px; padding: 8px; }}
    input[type='number'] {{ width: 120px; padding: 8px; }}
    button {{ padding: 8px 12px; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 12px; }}
    th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
    th {{ background: #f5f5f5; }}
    ul {{ margin-top: 8px; }}
    .row {{ display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }}
    .card {{ border: 1px solid #eee; padding: 12px; border-radius: 8px; background: #fafafa; }}
  </style>
</head>
<body>
  <h1>Single-Node Crawler UI</h1>
  <p class="muted">Live indexing and search while crawler runs.</p>

  <div class="card">
    <h2>Scan website</h2>
    <div class="muted">Enter an origin URL and depth, then start crawling.</div>
    <form method="post" action="/start">
      <div class="row">
        <label>Origin URL</label>
        <input type="text" name="origin" value="{origin_html}" placeholder="https://example.com" />
        <label>Depth</label>
        <input type="number" name="depth" min="0" max="20" value="{max_depth}" />
        <button type="submit">Start scan</button>
      </div>
    </form>
    <form method="post" action="/stop">
      <button type="submit">Stop scan</button>
      <span class="muted" style="margin-left:8px">Status: <strong id="running">{'running' if crawl_running else 'stopped'}</strong></span>
    </form>
  </div>

  <h2>Status</h2>
  <ul id="status">{status_items or "<li>No state yet</li>"}</ul>

  <h2>Recent activity</h2>
  <div class="muted">Latest fetched/failed pages (auto-refresh).</div>
  <table>
    <thead><tr><th>Status</th><th>Depth</th><th>URL</th></tr></thead>
    <tbody id="recent">{recent_table}</tbody>
  </table>

  <h2>Search</h2>
  <form method="get" action="/">
    <input type="text" name="q" value="{query_html}" placeholder="Search terms..." />
    <button type="submit">Search</button>
  </form>
  <table>
    <thead><tr><th>Score</th><th>Title</th><th>URL</th></tr></thead>
    <tbody>{table}</tbody>
  </table>

  <script>
    async function refresh() {{
      try {{
        const statusResp = await fetch('/status');
        const st = await statusResp.json();
        const statusEl = document.getElementById('status');
        const keys = Object.keys(st).sort();
        statusEl.innerHTML = keys.length ? keys.map(k => `<li><strong>${{k}}</strong>: ${{st[k]}}</li>`).join('') : '<li>No state yet</li>';
      }} catch (e) {{}}

      try {{
        const rResp = await fetch('/recent');
        const r = await rResp.json();
        const recentEl = document.getElementById('recent');
        recentEl.innerHTML = r.length ? r.map(x => {{
          const url = (x.url || '');
          return `<tr><td>${{x.status || ''}}</td><td>${{x.depth ?? ''}}</td><td><a href="${{url}}">${{url}}</a></td></tr>`;
        }}).join('') : "<tr><td colspan='3'>No pages fetched yet</td></tr>";
      }} catch (e) {{}}

      try {{
        const cfgResp = await fetch('/config');
        const cfg = await cfgResp.json();
        const runningEl = document.getElementById('running');
        runningEl.textContent = cfg.running ? 'running' : 'stopped';
      }} catch (e) {{}}
    }}

    setInterval(refresh, 1000);
  </script>
</body>
</html>
"""
    return page.encode("utf-8")


class CrawlController:
    def __init__(self, conn: sqlite3.Connection, max_frontier: int) -> None:
        self.conn = conn
        self.max_frontier = max_frontier
        self.crawler: CrawlerService | None = None
        self.search = SearchEngine(conn)
        self.origin = ""
        self.max_depth = 0

    def running(self) -> bool:
        return self.crawler is not None and self.crawler.thread is not None and self.crawler.thread.is_alive()

    def start(self, origin: str, max_depth: int) -> None:
        self.stop()
        self.origin = origin
        self.max_depth = max_depth
        self.crawler = CrawlerService(
            conn=self.conn,
            origin_url=origin,
            max_depth=max_depth,
            max_frontier=self.max_frontier,
        )
        self.crawler.start()

    def stop(self) -> None:
        if self.crawler is not None:
            self.crawler.stop()
        self.crawler = None

    def status(self) -> dict[str, int]:
        if self.crawler is None:
            return {}
        return self.crawler.status()

    def recent(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT url, depth, status, fetched_at
            FROM pages
            ORDER BY fetched_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        out: list[dict] = []
        for r in rows:
            out.append(
                {
                    "url": str(r["url"]),
                    "depth": int(r["depth"]),
                    "status": str(r["status"]),
                    "fetched_at": int(r["fetched_at"] or 0),
                }
            )
        return out


def run_web_ui(
    conn: sqlite3.Connection,
    crawler: CrawlerService | None,
    search_engine: SearchEngine | None,
    host: str = "127.0.0.1",
    port: int = 8080,
    max_frontier: int = 5000,
) -> None:
    init_db(conn)
    controller = CrawlController(conn, max_frontier=max_frontier)
    if crawler is not None and search_engine is not None:
        controller.crawler = crawler
        controller.search = search_engine
        controller.origin = getattr(crawler, "origin_url", "") or ""
        controller.max_depth = getattr(crawler.queue, "max_depth", 0) if getattr(crawler, "queue", None) else 0

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            params = urllib.parse.parse_qs(parsed.query)

            if parsed.path == "/status":
                payload = json.dumps(controller.status()).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            if parsed.path == "/search":
                q = (params.get("q") or [""])[0]
                results = controller.search.search(q, limit=10) if q.strip() else []
                payload = json.dumps(results).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            if parsed.path == "/recent":
                payload = json.dumps(controller.recent()).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            if parsed.path == "/config":
                payload = json.dumps(
                    {
                        "running": controller.running(),
                        "origin": controller.origin,
                        "depth": controller.max_depth,
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            if parsed.path != "/":
                self.send_response(404)
                self.end_headers()
                return

            q = (params.get("q") or [""])[0]
            results = controller.search.search(q, limit=10) if q.strip() else []
            payload = _render_home(
                crawl_running=controller.running(),
                origin=controller.origin,
                max_depth=controller.max_depth,
                status=controller.status(),
                recent=controller.recent(),
                query=q,
                results=results,
            )

            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            length = int(self.headers.get("Content-Length", "0") or "0")
            body = self.rfile.read(length) if length > 0 else b""
            form = urllib.parse.parse_qs(body.decode("utf-8", errors="ignore"))

            if parsed.path == "/start":
                origin = (form.get("origin") or [""])[0].strip()
                depth_raw = (form.get("depth") or ["0"])[0].strip()
                try:
                    depth = max(0, int(depth_raw))
                except ValueError:
                    depth = 0
                if origin:
                    controller.start(origin, depth)
                self.send_response(303)
                self.send_header("Location", "/")
                self.end_headers()
                return

            if parsed.path == "/stop":
                controller.stop()
                self.send_response(303)
                self.send_header("Location", "/")
                self.end_headers()
                return

            self.send_response(404)
            self.end_headers()

        def log_message(self, fmt: str, *args) -> None:
            return

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"web ui running on http://{host}:{port}")
    print("end with Ctrl+C")
    try:
        server.serve_forever()
    finally:
        controller.stop()
        server.server_close()

