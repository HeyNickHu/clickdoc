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
from socketserver import TCPServer

from PIL import Image

from ..annotator import COLORS, LIGHT
from ..document import _parse, _step, _validate_draft, step_limit
from ..editing import MARK_KINDS, STROKES
from ..exporter import export_guide, preview_documents
from ..preflight import inspect_steps
from ..publication import Publication
from ..recorder import Capture, View
from .delivery import Delivery

# In editable installations the files on disk can change during recording.
# Pin the assets when the renderer is imported so a running process can never
# start serving tools its already-loaded Python code does not support.
_ASSETS = {
    route: (Path(__file__).with_name(name).read_bytes(), mime + "; charset=utf-8")
    for route, name, mime in (
        ("", "index.html", "text/html"),
        ("appearance.js", "appearance.js", "text/javascript"),
        ("appearance.css", "appearance.css", "text/css"),
        ("library.css", "library.css", "text/css"),
        ("editor.css", "editor.css", "text/css"),
        ("projects.css", "projects.css", "text/css"),
        ("recording.js", "recording.js", "text/javascript"),
        ("projects.js", "projects.js", "text/javascript"),
        ("workspace.js", "workspace.js", "text/javascript"),
        ("workspace.css", "workspace.css", "text/css"),
        ("guide.js", "guide.js", "text/javascript"),
        ("publishing.js", "publishing.js", "text/javascript"),
        ("publishing.css", "publishing.css", "text/css"),
        ("editor.js", "editor.js", "text/javascript"),
    )
}


class LocalServer(ThreadingHTTPServer):
    """Only bind to loopback. Avoid HTTPServer's blocking reverse DNS lookup."""

    def server_bind(self):
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def __init__(self, handler):
        super().__init__(("127.0.0.1", 0), handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.host}{self.prefix}"


class BodySizeError(ValueError):
    """The posted data cannot fit in a single editor request."""


class ReviewServer(LocalServer):
    daemon_threads = False

    def server_close(self):
        self.delivery.close()
        super().server_close()

    def __init__(
        self, output: Path, title: str, captures: list[Capture], view: View = View.FULL
    ):
        self.delivery = Delivery()
        self.view = view
        self.output = output.resolve()
        self.selected_folder = None
        self.title = title
        self.captures = captures
        self.prefix = f"/{secrets.token_urlsafe(24)}/"
        self.lock = threading.Lock()
        self.preview_slots = threading.Semaphore(2)
        self.exported = False
        self.draft: dict | None = None
        super().__init__(Handler)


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

    def _png(self, capture, number, mode, settings=None):
        with self.server.preview_slots:
            boxes = {} if mode == "editor" else None
            image = capture.render(
                None if mode == "editor" else number, focus=mode == "focus", label_boxes=boxes
            )
            if mode in ("thumb", "preview"):
                size = (360, 220) if mode == "thumb" else (1440, 1200)
                image.thumbnail(size, Image.Resampling.LANCZOS)
            if settings and mode in ("full", "focus"):
                return self._send(
                    settings.encode(image),
                    "image/png" if settings.quality == 100 else "image/jpeg",
                )
            buf = io.BytesIO()
            image.save(buf, format="PNG", compress_level=1)
        self._send(buf.getvalue(), "image/png", label_boxes=boxes)

    def _document(self, data, title, steps, settings):
        mode = data.get("previewFormat", "html")
        if mode == "pdf":
            with self.server.preview_slots:
                return self._json(self.server.delivery.pdf(title, steps, settings))
        return self._json(preview_documents(title, steps, settings, mode=mode))

    def _pdf_page(self, route):
        match = re.fullmatch(r"pdf[.]([a-f0-9]{32})[.]([1-9][0-9]{0,6})", route)
        if match:
            page = self.server.delivery.page(match[1], int(match[2]))
            if page:
                return self._send(page, "image/png")
        return self.send_error(404)

    def do_GET(self):
        route = self._route()
        if route and route.startswith("pdf."):
            return self._pdf_page(route)
        if route in _ASSETS:
            return self._send(*_ASSETS[route])
        if route == "data":
            self.server.delivery.prepare()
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
                    "output": str(self.server.output),
                    "view": self.server.view.value,
                    "markKinds": MARK_KINDS,
                    "palette": COLORS,
                    "lightColors": LIGHT,
                    "strokes": STROKES,
                    "draft": self.server.draft,
                    "suggestions": [c.suggestion for c in self.server.captures],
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

    def _body(self, limit=8 * 1024 * 1024):
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= limit:
            raise BodySizeError(f"请求为空或超过 {limit // 1024**2} MiB")
        return self.rfile.read(size)

    def _render(self, data, captures):
        number, mode = data.get("number"), data.get("mode")
        if (
            type(number) is not int
            or not 1 <= number <= step_limit(captures)
            or mode not in ("thumb", "editor", "full", "focus")
        ):
            raise ValueError("预览参数无效")
        step = _step(data.get("step"), captures)
        if not step.capture:
            raise ValueError("纯文字步骤没有图片")
        return self._png(
            step.capture,
            number,
            mode,
            Publication.parse(data["imageOptions"]) if "imageOptions" in data else None,
        )

    def do_POST(self):
        server = self.server
        route = self._route()
        if route not in (
            "export",
            "render",
            "document",
            "draft",
            "progress",
            "folder",
            "check",
        ):
            return self.send_error(404)
        if (
            self.headers.get("Origin") not in (None, f"http://{server.host}")
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(403)
        try:
            data = json.loads(self._body())
            if not isinstance(data, dict):
                raise TypeError("格式无效")
            if route == "progress":
                return self._json(server.delivery.status(data.get("job")))
            if route == "check":
                server.delivery.prepare()
                return self._json(inspect_steps(data, server.captures))
            if route == "folder":
                try:
                    folder = server.delivery.pick(server.selected_folder or server.output)
                except (OSError, ValueError) as exc:
                    return self._json({"error": str(exc)}, 400)
                if folder:
                    server.selected_folder = folder
                return self._json({"output": str(folder) if folder else None})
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
                return self._render(data, server.captures)
            title, steps = _parse(data, server.captures)
            settings = Publication.parse(data.get("publication", {}))
            if route == "document":
                return self._document(data, title, steps, settings)
        except BodySizeError as exc:
            return self._json({"error": str(exc)}, 413)
        except (ValueError, TypeError, RecursionError, OverflowError):
            return self._json({"error": "请检查步骤、标注和裁剪范围"}, 400)
        except OSError as exc:
            return self._json({"error": str(exc)}, 500)

        with server.lock:
            if server.exported:
                return self._json({"error": "已导出"}, 409)
            # Temporary sessions only write to the CLI target or a native selection.
            dest = server.output
            if data.get("output", str(dest)) != str(dest):
                dest = server.selected_folder
                if not dest or data["output"] != str(dest) or dest.resolve() != dest:
                    return self._json({"error": "请重新选择导出文件夹"}, 400)
            try:
                progress = server.delivery.begin(data.get("job", ""))
                export_guide(dest, title, steps, settings, progress=progress)
            except (OSError, ValueError) as exc:
                return self._json({"error": str(exc)}, 500)
            server.output = dest
            server.exported = True
            server.draft = None
        try:
            result = server.delivery.result(server.output, settings.formats)
            if data.get("reveal") is True:
                try:
                    server.delivery.launch(result["files"][0]["key"], "reveal")
                except (ValueError, OSError) as exc:
                    result["warning"] = str(exc)
            self._json(result)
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
        return server.output
