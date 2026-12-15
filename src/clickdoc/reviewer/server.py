"""One ephemeral, capability-protected review session per recording."""

import io
import json
import re
import secrets
import threading
import webbrowser
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image

from ..exporter import Step, export_guide
from ..recorder import Capture, View


def _parse(data: dict, captures: list[Capture]) -> tuple[str, list[Step]]:
    def field(obj, key):
        if not isinstance(obj, dict) or not isinstance(obj.get(key), str):
            raise TypeError("缺少文本字段")
        value = obj[key]
        value.encode("utf-8")
        return value

    title = field(data, "title")
    if not isinstance(data.get("steps"), list) or not data["steps"]:
        raise ValueError("请至少保留一个步骤")
    steps = []
    seen = set()
    for item in data["steps"]:
        idx = item.get("id") if isinstance(item, dict) else None
        if type(idx) is not int or not 0 <= idx < len(captures) or idx in seen:
            raise ValueError("步骤无效或重复")
        seen.add(idx)
        steps.append(
            Step(
                captures[idx],
                field(item, "title"),
                field(item, "description"),
                View(item.get("view", "full")),
            )
        )
    return title, steps


class ReviewServer(ThreadingHTTPServer):
    daemon_threads = False  # Finish reading raw images before the temporary directory closes.

    def __init__(
        self, output: Path, title: str, captures: list[Capture], view: View = View.FULL
    ):
        self.view = view
        self.output = output
        self.title = title
        self.captures = captures
        self.prefix = f"/{secrets.token_urlsafe(24)}/"
        self.lock = threading.Lock()
        self.preview_slots = threading.Semaphore(2)
        self.exported = False
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.host}{self.prefix}"


class Handler(BaseHTTPRequestHandler):
    server: ReviewServer
    timeout = 5

    def log_message(self, *args):
        pass  # Do not log the capability URL.

    def _send(self, body: bytes, mime: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status=200):
        self._send(json.dumps(data).encode(), "application/json", status)

    def _route(self):
        if self.headers.get("Host") == self.server.host and self.path.startswith(
            self.server.prefix
        ):
            return self.path[len(self.server.prefix) :]
        return None

    def do_GET(self):
        route = self._route()
        if route == "":
            return self._send(
                Path(__file__).with_name("index.html").read_bytes(), "text/html; charset=utf-8"
            )
        if route == "data":
            return self._json(
                {
                    "title": self.server.title,
                    "view": self.server.view.value,
                    "windows": [c.window_name for c in self.server.captures],
                }
            )
        match = re.fullmatch(r"(preview|full)/(\d{1,8})/(\d{1,8})(/focus)?", route or "")
        if match:
            idx, number = map(int, match.groups()[1:3])
            count = len(self.server.captures)
            if idx < count and 1 <= number <= count:
                with self.server.preview_slots:
                    image = self.server.captures[idx].render(number, focus=bool(match[4]))
                    if match[1] == "preview":
                        image.thumbnail((1440, 1200), Image.Resampling.LANCZOS)
                    buf = io.BytesIO()
                    image.save(buf, format="PNG", compress_level=1)
                return self._send(buf.getvalue(), "image/png")
        self.send_error(404)

    def do_POST(self):
        server = self.server
        if self._route() != "export":
            return self.send_error(404)
        if (
            self.headers.get("Origin") not in (None, f"http://{server.host}")
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8 * 1024 * 1024:
                return self._json({"error": "请求为空或超过 8 MiB"}, 413)
            title, steps = _parse(json.loads(self.rfile.read(size)), server.captures)
        except (ValueError, TypeError, RecursionError):
            return self._json({"error": "请检查步骤内容及编号"}, 400)

        with server.lock:
            if server.exported:
                return self._json({"error": "已导出"}, 409)
            try:
                export_guide(server.output, title, steps)
            except (OSError, ValueError) as exc:
                return self._json({"error": str(exc)}, 500)
            server.exported = True
        try:
            self._json({"output": str(server.output)})
        finally:
            server.shutdown()


def review(
    output: Path,
    title: str,
    captures: list[Capture],
    report: Callable[[str], None],
    view: View = View.FULL,
):
    with ReviewServer(output, title, captures, view) as server:
        report(f"请在浏览器审核，若未自动打开请访问 {server.url}")
        report("请保持终端运行。再次按 Ctrl+C 将放弃本次录制。")
        try:
            webbrowser.open(server.url)
        except webbrowser.Error:
            pass
        server.serve_forever(poll_interval=0.15)
