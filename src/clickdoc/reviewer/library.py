"""Local project library and recording controls under one random URL."""

import json
import os
import re
import secrets
import threading
import time
import webbrowser
from pathlib import Path
from queue import Queue

from ..annotator import COLORS, LIGHT
from ..archive import LIMIT, backup, restore
from ..document import _field, _parse, _step
from ..editing import MARK_KINDS, STROKES
from ..preflight import inspect_steps
from ..projects import PROJECT_ID, Conflict, Library, available_output, geometry
from ..publication import Publication
from ..recorder import Recorder
from ..recovery import atomic_json, recording_workspace
from ..sources import SourcePicker
from ..window import active_window, prepare_desktop
from .delivery import Delivery
from .server import _ASSETS, BodySizeError, Handler, LocalServer

_FILES = {
    name: (Path(__file__).with_name(name).read_bytes(), mime + "; charset=utf-8")
    for name, mime in (
        ("settings.js", "text/javascript"),
        ("settings.css", "text/css"),
        ("library.html", "text/html"),
        ("library.js", "text/javascript"),
    )
}


_FILES["app.png"] = (Path(__file__).with_name("app.png").read_bytes(), "image/png")


class Recording:
    """One foreground recording. The HTTP thread only sends controls to the main thread."""

    def __init__(self, pid, params, target=None, *, native=False, embedded=False):
        self.native = native
        self.embedded = embedded
        self.target = target
        self.controls = Queue(maxsize=8)
        self.pid = pid
        self.params = params
        self.key = secrets.token_hex(8)
        self.stop = threading.Event()
        self.countdown_seconds = 3 if native else 5
        # The Mac host clears this while the overlay is on screen.
        self.countdown_hidden = threading.Event()
        self.countdown_hidden.set()
        self.last_poll = time.monotonic()
        self.state = {"message": "正在准备录制…"}

    def stopped(self):
        # A hidden WKWebView can suspend timers. Its app owns the recording lifetime.
        return self.stop.is_set() or (
            not (self.native or self.embedded) and time.monotonic() - self.last_poll > 30
        )

    def count_down(self, progress):
        try:
            for n in range(self.countdown_seconds, 0, -1):
                self.state["countdown"] = n
                label = self.target.app if self.target else "目标窗口"
                if self.target and self.target.id < 0:
                    progress(f"{n} 秒后开始跨应用录制，请移开不想录入的内容")
                else:
                    progress(f"请切换到{label}，{n} 秒后开始录制")
                if self.stop.wait(1):
                    return False
        finally:
            self.state.pop("countdown", None)
        if not self.countdown_hidden.wait(timeout=2):
            raise RuntimeError("倒计时窗口未能关闭，请重新录制")
        return not self.stop.is_set()

    def run(self, library, report):
        def progress(message):
            self.state = {**self.state, "message": message}
            report(message)

        def update(elapsed, count, paused):
            self.state = {**self.state, "elapsed": elapsed, "count": count, "paused": paused}

        try:
            prepare_desktop()
            from pynput import mouse  # noqa: F401

            if not self.count_down(progress):
                self.state = {"done": True}
                return
            target = self.target or active_window()
            if (
                not target
                or self.key in target.title
                or (self.embedded and target.pid == os.getpid())
            ):
                raise RuntimeError("请在倒计时内切换到目标窗口，再开始录制")
            progress(
                f"正在录制 {target.app}，可在悬浮条或菜单栏中结束录制"
                if self.native or self.embedded
                else f"正在录制 {target.app}，返回浏览器点击「停止录制」"
            )
            title = "补录片段" if self.pid else self.params.get("title")
            with recording_workspace(library, title) as (folder, checkpoint):
                recorder = Recorder(
                    target,
                    Path(folder),
                    debounce=self.params.get("debounce", 0.8),
                    exclude_title=self.key,
                    floating=self.params.get("floating", True) is True,
                    auto_title=self.params.get("autoTitle") is True,
                    controls=self.controls,
                    on_status=update,
                    checkpoint=checkpoint,
                )
                recorder.run(progress, stop=self.stopped)
                self.state = {
                    **self.state,
                    "finishing": True,
                    "message": "录制已结束，正在保存步骤…",
                }
                if not recorder.captures:
                    self.state = {"done": True, "error": "未记录到有效点击"}
                    return
                if self.pid:
                    try:
                        library.insert(
                            self.pid,
                            recorder.captures,
                            self.params["position"],
                            self.params["revision"],
                        )
                    except Conflict:
                        self.pid = library.create("补录片段", recorder.captures)
                        report("原项目已更新，已将录制另存为新项目")
                else:
                    self.pid = library.create(
                        self.params.get("title") or "操作指南", recorder.captures
                    )
                self.state = {"done": True, "id": self.pid}
                report(f"录制已保存至项目 {self.pid}")
        except KeyboardInterrupt:
            self.state = {"done": True}
        except Exception as exc:  # noqa: BLE001 - report platform-specific listener errors to the browser
            self.state = {"done": True, "error": str(exc) or "无法录制，请检查系统权限"}
            report(self.state["error"])


class LibraryServer(LocalServer):
    daemon_threads = False

    def server_close(self):
        self.delivery.close()
        super().server_close()

    def __init__(self, library: Library, desktop=None):
        self.desktop = desktop
        self.closing = False
        self.picker = SourcePicker()
        self.delivery = Delivery()
        self.library = library
        # A random port and non-persistent WKWebView make origin storage unsuitable.
        self.appearance = "system"
        path = library.root / "appearance.json"
        if path.is_file() and not path.is_symlink():
            try:
                mode = json.loads(path.read_text(encoding="utf-8"))
                if mode in ("light", "dark"):
                    self.appearance = mode
            except (OSError, ValueError, RecursionError):
                pass
        self.prefix = f"/{secrets.token_urlsafe(24)}/"
        self.preview_slots = threading.Semaphore(2)
        self.pending = threading.Event()
        self.lock = threading.Lock()
        self.job: Recording | None = None
        super().__init__(LibraryHandler)

    def recording(self, pid, action, data, *, native=False):
        with self.lock:
            if action == "record":
                if self.closing:
                    raise Conflict("应用正在退出")
                if self.job and not self.job.state.get("done"):
                    raise Conflict("已有录制正在进行")
                if pid:
                    p = self.library.read(pid, revision_of(data))
                    position = data.get("position")
                    if type(position) is not int or not 0 <= position <= len(
                        p["draft"]["doc"]["steps"]
                    ):
                        raise ValueError("插入位置无效")
                else:
                    _field(data, "title")
                prefs = self.desktop.preferences.values if self.desktop else {}
                data = {**data, "debounce": prefs.get("debounce", 0.8)}
                for option in ("autoTitle", "floating"):
                    if option in prefs:
                        data.setdefault(option, prefs[option])
                self.job = Recording(
                    pid,
                    data,
                    self.picker.resolve(data),
                    native=native,
                    embedded=self.desktop is not None,
                )
                if prefs:
                    self.job.countdown_seconds = prefs["quick" if native else "countdown"]
                self.pending.set()
            job = self.job
            if not job or (action != "record" and data.get("job") != job.key):
                raise Conflict("录制已结束或被其他窗口替换")
            if action in ("pause", "undo"):
                if "elapsed" not in job.state or job.controls.full():
                    raise Conflict("请等待录制开始或上一操作完成")
                job.controls.put_nowait(action)
            if action == "stop":
                job.stop.set()
            job.last_poll = time.monotonic()
            return {**job.state, "job": job.key}


def revision_of(data):
    value = data.get("revision")
    if type(value) is not int or value < 1:
        raise ValueError("无效的项目版本")
    return value


class LibraryHandler(Handler):
    server: LibraryServer

    def do_GET(self):
        self._handle(False)

    def do_POST(self):
        self._handle(True)

    def _handle(self, post):
        route = self._route()
        if route is None:
            return self.send_error(404)
        match = re.fullmatch(rf"p/({PROJECT_ID})/([a-z0-9.]*)", route)
        pid, action = match.groups() if match else (None, route)
        try:
            if not post:
                return self._get(pid, action)
            if self.headers.get("Origin") not in (None, f"http://{self.server.host}"):
                return self.send_error(403)
            mime = self.headers.get_content_type()
            if not pid and action == "restore" and mime == "application/octet-stream":
                return self._json({"id": restore(self.server.library, self._body(LIMIT))})
            if pid and action == "image" and mime == "application/octet-stream":
                with self.server.preview_slots:
                    return self._json(
                        self.server.library.import_image(pid, self._body(32 * 1024 * 1024))
                    )
            if mime != "application/json":
                return self.send_error(403)
            data = json.loads(self._body())
            if not isinstance(data, dict):
                raise TypeError("无效请求")
            return self._post(pid, action, data)
        except BodySizeError as exc:
            return self._json({"error": str(exc)}, 413)
        except Conflict as exc:
            return self._json({"error": str(exc)}, 409)
        except (TypeError, KeyError, AttributeError, RecursionError, OverflowError):
            return self._json({"error": "请检查项目数据与标注"}, 400)
        except (ValueError, OSError) as exc:
            return self._json({"error": str(exc)}, 400)

    def _get(self, pid, action):
        lib = self.server.library
        if re.fullmatch(r"thumbnail[.][0-9a-f]{32}", action):
            with self.server.preview_slots:
                return self._send(
                    self.server.picker.thumbnail(action.split(".")[1]), "image/jpeg"
                )
        if pid and action.startswith("pdf."):
            return self._pdf_page(action)
        if not action:
            body, mime = _ASSETS[""] if pid else _FILES["library.html"]
            if self.server.desktop:
                body = body.replace(b"<body", b"<body data-desktop", 1)
                body = body.replace(
                    b"</head>",
                    b'<link rel="stylesheet" href="settings.css"><script defer src="settings.js"></script></head>',
                )
            attr = f'<html data-appearance="{self.server.appearance}"'.encode()
            return self._send(body.replace(b"<html", attr, 1), mime)
        if action == "desktop" and self.server.desktop:
            return self._json(self.server.desktop.info())
        if action in _FILES or action in _ASSETS:
            return self._send(*(_FILES.get(action) or _ASSETS[action]))
        if not pid and action in ("projects", "trash"):
            return self._json(lib.summaries(deleted=action == "trash"))
        if pid and action in ("data", "cover"):
            p = lib.read(pid)
            if action == "cover":
                for i, item in enumerate(p["draft"]["doc"]["steps"], 1):
                    if "asset" in item:
                        step = _step(item, lib.sources(p, item["asset"]))
                        return self._png(step.capture, i, "thumb")
                return self.send_error(404)
            self.server.delivery.prepare()
            try:
                sources = lib.sources(p)
                dimensions = {k: geometry(sources[k]) for k in p["assets"]}
            except (OSError, ValueError):
                for i, step in enumerate(p["draft"]["doc"]["steps"], 1):
                    if "asset" not in step:
                        continue
                    key = step["asset"]
                    try:
                        geometry(lib.sources(p, key)[key])
                    except (ValueError, OSError) as exc:
                        raise ValueError(f"第 {i} 步原图缺失或损坏，请从项目包恢复") from exc
                raise
            return self._json(
                {
                    "project": pid,
                    "drawing": {
                        k: self.server.desktop.preferences.values[k]
                        for k in ("stroke", "color")
                    }
                    if self.server.desktop
                    else {},
                    "draft": p["draft"],
                    "windows": [],
                    "geometry": dimensions,
                    "palette": COLORS,
                    "lightColors": LIGHT,
                    "strokes": STROKES,
                    "markKinds": MARK_KINDS,
                    "output": p["output"]
                    if p.get("receipt")
                    else str(available_output(Path(p["output"]))),
                }
            )
        return self.send_error(404)

    def _post(self, pid, action, data):
        lib = self.server.library
        if self.server.desktop and action in (
            "settings",
            "configure",
            "updates",
            "external",
            "welcomed",
            "dismiss",
        ):
            return self._json(self.server.desktop.settings(action, data))
        if action == "appearance":
            mode = _field(data, "mode")
            if mode not in ("system", "light", "dark"):
                raise ValueError("外观选项无效")
            with lib.writing():
                atomic_json(lib.root / "appearance.json", mode)
                self.server.appearance = mode
                if self.server.desktop:
                    self.server.desktop.events.put(("appearance", mode))
            return self._json({"mode": mode})
        if action == "permission" and self.server.desktop:
            self.server.desktop.permission(_field(data, "kind"))
            return self._json({"ok": True})
        if action == "sources":
            return self._json(self.server.picker.preview(_field(data, "mode")))
        if action in ("record", "status", "stop", "pause", "undo"):
            return self._json(self.server.recording(pid, action, data))
        if not pid and action == "create":
            return self._json({"id": lib.create(_field(data, "title").strip() or "操作指南")})
        if not pid:
            return self.send_error(404)
        if action == "savebackup" and self.server.desktop:
            self.server.desktop.events.put(("backup", (pid, revision_of(data))))
            return self._json({"ok": True})
        if action == "backup":
            return self._send(backup(lib, pid, revision_of(data)), "application/octet-stream")
        if action == "check":
            self.server.delivery.prepare()
            project = lib.read(pid)
            try:
                sources = lib.sources(project)
            except ValueError:
                sources = {}
                for key in project["assets"]:
                    try:
                        sources.update(lib.sources(project, key))
                    except ValueError:
                        pass
            return self._json(inspect_steps(data, sources))
        if action == "duplicate":
            key = lib.duplicate(pid, _field(data, "title"), revision_of(data))
            return self._json({"id": key})
        if action == "rename":
            lib.rename(pid, _field(data, "title"), revision_of(data))
        elif action == "delete":
            lib.delete(pid, revision_of(data))
        elif action in ("undelete", "purge"):
            lib.undelete(pid, revision_of(data), purge=action == "purge")
        elif action == "rollback":
            lib.rollback(pid, revision_of(data))
        elif action == "draft":
            base = data.pop("base", None)
            lib.save(pid, data, base)
        elif action == "progress":
            return self._json(self.server.delivery.status(_field(data, "job")))
        elif action == "launch":
            self.server.delivery.launch(_field(data, "key"), _field(data, "action"))
        elif action == "folder":
            project = lib.read(pid)
            current = Path(_field(data, "output") or project["output"])
            folder = self.server.delivery.pick(current.absolute(), allow_existing=True)
            return self._json({"output": str(lib.output(folder)) if folder else None})
        elif action == "destination":
            return self._json(lib.export_plan(pid, _field(data, "output")))
        elif action == "export":
            revision = revision_of(data)
            doc = lib.read(pid, revision)["draft"]["doc"]
            formats = doc.get("publication", {}).get("formats", Publication.formats)
            progress = self.server.delivery.begin(data.get("job", ""))
            dest = lib.export(
                pid,
                _field(data, "output"),
                revision,
                progress=progress,
                overwrite=data.get("overwrite") is True,
            )
            result = self.server.delivery.result(dest, formats)
            return self._json(result)
        elif action in ("render", "document"):
            project = lib.read(pid)
            if action == "render":
                key = _field(data.get("step"), "asset")
                return self._render(data, lib.sources(project, key))
            return self._document(
                data,
                *_parse(data, lib.sources(project)),
                Publication.parse(data.get("publication", {})),
            )
        else:
            return self.send_error(404)
        return self._json({"ok": True})


def serve(library, report, pid=None):
    if pid:
        library.read(pid)
    with LibraryServer(library) as server:
        url = server.url + (f"p/{pid}/" if pid else "")
        report(f"本地项目库已启动，浏览器未打开时请访问 {url}")
        report(
            "原图（含未打码内容）和草稿保存在本机。按 Ctrl+C 退出，之后可运行 clickdoc 重新打开。"
        )
        worker = threading.Thread(target=server.serve_forever, args=(0.15,), daemon=True)
        worker.start()
        try:
            try:
                webbrowser.open(url)
            except webbrowser.Error:
                pass
            while True:
                if not server.pending.wait(timeout=0.5):
                    continue
                server.pending.clear()
                server.job.run(library, report)
        except KeyboardInterrupt:
            report("已退出本地项目库。")
        finally:
            server.shutdown()
    library.close()
