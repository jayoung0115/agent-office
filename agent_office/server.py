"""Local read-only office for coding agents. Run with python3 -m agent_office."""
import argparse
import json
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import antigravity_scan, claude_scan, codex_scan
from .names import add_names
from .task_text import safe_label

STATIC = Path(__file__).parent / "static"
SCANNERS = {
    "Codex": codex_scan.scan,
    "Claude Code": claude_scan.scan,
    "Antigravity": antigravity_scan.scan,
}


class Office:
    def __init__(self, root, hours=24, home=None, names=False, tasks=False):
        self.root = root.resolve()
        self.names = names
        self.tasks = tasks
        self.home = home or Path.home()
        self.hours = hours
        self.lock = threading.Lock()
        self.cached = None

    def _person(self, person):
        result = {k: person[k] for k in ("status", "activity", "name", "updated")}
        if self.tasks:
            for key in ("task", "focus"):
                label = safe_label(person.get(key))
                if label:
                    result[key] = label
        return result

    def snapshot(self):
        with self.lock:
            now = time.time()
            if self.cached and now - self.cached["now"] < 2:
                return self.cached
            sessions, failures = [], []
            for provider, scan in SCANNERS.items():
                try:
                    options = {"tasks": True} if self.tasks else {}
                    rows = scan(
                        self.home, self.root, now - self.hours * 3600, now, **options
                    )
                    for row in rows:
                        relative = Path(row["cwd"]).resolve().relative_to(self.root)
                        if not row["agents"]:
                            continue
                        sessions.append({
                            "provider": provider,
                            "path": str(relative),
                            "id": row["id"],
                            "updated": row["updated"],
                            "agents": [self._person(a) for a in row["agents"]],
                        })
                except Exception:
                    failures.append(provider)
            if self.names or self.tasks:
                add_names(self.home, sessions)
            if self.tasks:
                for session in sessions:
                    title = safe_label(session.get("title"))
                    if title:
                        session["agents"][0].setdefault("task", title)
                    if not self.names:
                        session.pop("title", None)
            self.cached = dict(
                now=now, hours=self.hours, root=self.root.name or str(self.root),
                sessions=sessions, failures=failures, tasks=self.tasks,
            )
            return self.cached


def page():
    """Bundle the UI locally so a standalone demo also works via file://."""
    def read(name):
        return (STATIC / name).read_text(encoding="utf-8")

    return (
        read("index.html")
        .replace("/*STYLE*/", read("office.css"))
        .replace("/*GRAPHICS*/", read("pixels.js"))
        .replace("/*APP*/", read("office.js"))
    ).encode()


class OfficeHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # The access path contains a private token.

    def do_GET(self):
        path = urlsplit(self.path).path
        if self.headers.get("Host") not in self.server.hosts:
            return self.send_error(403)
        if path == self.server.prefix:
            body, mime = self.server.page, "text/html"
        elif path == self.server.prefix + "status":
            body = json.dumps(self.server.office.snapshot()).encode()
            mime = "application/json"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; "
            "script-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'",
        )
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


def make_server(office, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), OfficeHandler)
    server.hosts = {
        f"{name}:{server.server_port}" for name in ("localhost", "127.0.0.1")
    }
    server.prefix = "/" + secrets.token_urlsafe(18) + "/"
    server.page = page()
    server.office = office
    return server


def main():
    parser = argparse.ArgumentParser(description="Agent Office · 세션 모니터")
    parser.add_argument("directory", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--hours", type=int, default=24, help="표시할 최근 시간 (기본 24)")
    parser.add_argument("--open", action="store_true", help="브라우저에서 열기")
    parser.add_argument("--names", action="store_true", help="저장된 세션 이름 표시")
    parser.add_argument(
        "--tasks", action="store_true", help="직원별 업무명과 최근 작업 대상 표시"
    )
    parser.add_argument("--demo-html", type=Path, help="오프라인 데모 HTML 저장 후 종료")
    args = parser.parse_args()
    if args.demo_html:
        with args.demo_html.open("xb") as output:
            output.write(page())
        return
    root = args.directory.expanduser().resolve()
    if not root.is_dir() or args.hours <= 0 or not 0 <= args.port <= 65535:
        parser.error("폴더와 시간 범위, 포트 번호를 확인하세요.")
    try:
        office = Office(root, args.hours, names=args.names, tasks=args.tasks)
        server = make_server(office, args.port)
    except OSError as exc:
        parser.error(f"{exc} (자동 포트 선택은 --port 0)")
    with server:
        url = f"http://127.0.0.1:{server.server_port}{server.prefix}"
        print(f"Agent Office · {root}\n{url}\n종료하려면 Ctrl+C", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
