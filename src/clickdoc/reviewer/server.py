"""One ephemeral, capability-protected review session per recording."""

import io
import json
import math
import re
import secrets
import threading
import webbrowser
from collections.abc import Callable
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image

from ..annotator import COLORS, LIGHT
from ..editing import MARK_KINDS, STROKES, parse_edits
from ..exporter import Step, export_guide, preview_documents
from ..recorder import Capture, View

# In editable installations the files on disk can change during recording.
# Pin the assets when the renderer is imported so a running process can never
# start serving tools its already-loaded Python code does not support.
_ASSETS = {
    route: (Path(__file__).with_name(name).read_bytes(), mime + "; charset=utf-8")
    for route, name, mime in (
        ("", "index.html", "text/html"),
        ("editor.css", "editor.css", "text/css"),
        ("editor.js", "editor.js", "text/javascript"),
    )
}


def _field(obj, key):
    if not isinstance(obj, dict) or not isinstance(obj.get(key), str):
        raise TypeError("缺少文本字段")
    value = obj[key]
    value.encode("utf-8")
    return value


def _step(item, captures: list[Capture]) -> Step:
    idx = item.get("id") if isinstance(item, dict) else None
    if type(idx) is not int or not 0 <= idx < len(captures):
        raise ValueError("步骤无效")
    capture = captures[idx]
    with Image.open(capture.raw) as image:
        width, height = image.size
    edits = parse_edits(item.get("edits", {}), (width, height))
    point = item.get("point", [capture.x, capture.y])
    if (
        not isinstance(point, list)
        or len(point) != 2
        or not all(type(v) in (int, float) and math.isfinite(v) for v in point)
    ):
        raise ValueError("点击位置无效")
    x, y = point
    left, top, right, bottom = edits.crop or (0, 0, width, height)
    if not (left <= x < right and top <= y < bottom):
        raise ValueError("点击位置超出裁剪范围")
    window = _field(item, "window") if "window" in item else capture.window_name
    return Step(
        replace(capture, edits=edits, x=x, y=y, window_name=window),
        _field(item, "title"),
        _field(item, "description"),
        View(item.get("view", "full")),
    )


def _parse(data: dict, captures: list[Capture]) -> tuple[str, list[Step]]:
    title = _field(data, "title")
    if not isinstance(data.get("steps"), list) or not 1 <= len(data["steps"]) <= len(captures):
        raise ValueError("步骤数量无效")
    steps = []
    seen = set()
    for item in data["steps"]:
        step = _step(item, captures)
        if item["id"] in seen:
            raise ValueError("重复步骤")
        seen.add(item["id"])
        steps.append(step)
    return title, steps


def _validate_draft(data: dict, captures: list[Capture]):
    """A restored document also needs editor fields omitted by older export clients."""
    doc = data.get("doc")
    _parse(doc, captures)
    revision = data.get("revision")
    active = data.get("active")
    if type(revision) is not int or not 1 <= revision < 2**53:
        raise ValueError("草稿版本无效")
    if type(active) is not int or not any(s["id"] == active for s in doc["steps"]):
        raise ValueError("当前步骤无效")
    for step in doc["steps"]:
        if not {"window", "view", "point", "edits"} <= step.keys():
            raise ValueError("草稿字段不完整")
        if not {"marks", "ring"} <= step["edits"].keys():
            raise ValueError("编辑数据不完整")
        seen = set()
        for mark in step["edits"]["marks"]:
            number = mark.get("listNo")
            if type(number) is not int or not 1 <= number <= 10**9:
                raise ValueError("标注编号无效")
            key = mark["kind"], number
            if key in seen:
                raise ValueError("标注编号重复")
            seen.add(key)


class ReviewServer(ThreadingHTTPServer):
    daemon_threads = False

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
        self.draft: dict | None = None
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.host}{self.prefix}"


class Handler(BaseHTTPRequestHandler):
    server: ReviewServer
    timeout = 10

    def log_message(self, *args):
        pass

    def _send(self, body: bytes, mime: str, status: int = 200, *, label_boxes=None):
        try:
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            )
            if label_boxes:
                self.send_header(
                    "X-Label-Boxes", json.dumps(label_boxes, separators=(",", ":"))
                )
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # Superseded previews may be cancelled by the browser.

    def _json(self, data, status=200):
        self._send(json.dumps(data).encode(), "application/json", status)

    def _route(self):
        if self.headers.get("Host") == self.server.host and self.path.startswith(
            self.server.prefix
        ):
            return self.path[len(self.server.prefix) :]
        return None

    def _png(self, capture, number, mode):
        with self.server.preview_slots:
            boxes = {} if mode == "editor" else None
            image = capture.render(
                None if mode == "editor" else number, focus=mode == "focus", label_boxes=boxes
            )
            if mode in ("thumb", "preview"):
                size = (360, 220) if mode == "thumb" else (1440, 1200)
                image.thumbnail(size, Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            image.save(buf, format="PNG", compress_level=1)
        self._send(buf.getvalue(), "image/png", label_boxes=boxes)

    def do_GET(self):
        route = self._route()
        if route in _ASSETS:
            return self._send(*_ASSETS[route])
        if route == "data":
            geometry = []
            for capture in self.server.captures:
                with Image.open(capture.raw) as im:
                    geometry.append(
                        {
                            "width": im.width,
                            "height": im.height,
                            "scale": capture.scale,
                            "point": [capture.x, capture.y],
                        }
                    )
            return self._json(
                {
                    "title": self.server.title,
                    "view": self.server.view.value,
                    "markKinds": MARK_KINDS,
                    "palette": COLORS,
                    "lightColors": LIGHT,
                    "strokes": STROKES,
                    "draft": self.server.draft,
                    "windows": [c.window_name for c in self.server.captures],
                    "geometry": geometry,
                }
            )
        match = re.fullmatch(r"(preview|full)/(\d{1,8})/(\d{1,8})(/focus)?", route or "")
        if match:
            idx, number = map(int, match.groups()[1:3])
            count = len(self.server.captures)
            if idx < count and 1 <= number <= count:
                return self._png(
                    self.server.captures[idx], number, "focus" if match[4] else match[1]
                )
        self.send_error(404)

    def do_POST(self):
        server = self.server
        route = self._route()
        if route not in ("export", "render", "document", "draft"):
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
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise TypeError("格式无效")
            if route == "draft":
                _validate_draft(data, server.captures)
                with server.lock:
                    # A slower request must never overwrite a more recent edit.
                    if server.exported or (
                        server.draft and data["revision"] <= server.draft["revision"]
                    ):
                        return self._json({"error": "草稿已更新，请检查其他审核页"}, 409)
                    server.draft = data
                return self._json({"revision": data["revision"]})
            if route == "render":
                number, mode = data.get("number"), data.get("mode")
                if (
                    type(number) is not int
                    or not 1 <= number <= len(server.captures)
                    or mode not in ("thumb", "editor", "full", "focus")
                ):
                    raise ValueError("预览参数无效")
                step = _step(data.get("step"), server.captures)
                return self._png(step.capture, number, mode)
            title, steps = _parse(data, server.captures)
            if route == "document":
                return self._json(preview_documents(title, steps))
        except (ValueError, TypeError, RecursionError, OverflowError):
            return self._json({"error": "请检查步骤、标注和裁剪范围"}, 400)
        except OSError as exc:
            return self._json({"error": str(exc)}, 500)

        with server.lock:
            if server.exported:
                return self._json({"error": "已导出"}, 409)
            try:
                export_guide(server.output, title, steps)
            except (OSError, ValueError) as exc:
                return self._json({"error": str(exc)}, 500)
            server.exported = True
            server.draft = None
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
        report(
            "草稿自动保存在本机内存中，可用原链接恢复。请保持终端运行，再按 Ctrl+C 将放弃录制和草稿。"
        )
        try:
            webbrowser.open(server.url)
        except webbrowser.Error:
            pass
        server.serve_forever(poll_interval=0.15)
