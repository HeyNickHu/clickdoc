"""Coordinate the menu, HTTP editor and single local recording worker."""

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from queue import SimpleQueue
from tempfile import NamedTemporaryFile

from .archive import backup
from .preferences import DEFAULTS, MODIFIERS, Preferences, validate
from .projects import Library
from .recovery import atomic_json
from .reviewer.library import LibraryServer
from .updates import LINKS, VERSION, check_update


class Desktop:
    def __init__(self, library: Library):
        self.events = SimpleQueue()
        self.permissions = dict
        self.shortcuts = {}
        self.preferences = library.preferences = Preferences(library.root)
        self.configure = self.preferences.save
        self.welcome = library.root / "welcomed.json"
        self.session = library.root / "editor-session.json"
        self.interrupted = None
        self.dismissals = library.root / "dismissed-recoveries.json"
        self.dismissed = []
        if self.dismissals.is_file() and not self.dismissals.is_symlink():
            try:
                history = json.loads(self.dismissals.read_text(encoding="utf-8"))
                if isinstance(history, list):
                    self.dismissed = [key for key in history if isinstance(key, str)][-100:]
            except (ValueError, OSError, RecursionError):
                pass
        if self.session.is_file() and not self.session.is_symlink():
            try:
                pid = json.loads(self.session.read_text(encoding="utf-8"))
                if isinstance(pid, str):
                    self.interrupted = library.read(pid)["id"]
            except (ValueError, OSError, KeyError, TypeError):
                pass
        self.server = LibraryServer(library, desktop=self)
        self.http = threading.Thread(
            target=self.server.serve_forever, args=(0.15,), daemon=True
        )
        self.worker = threading.Thread(target=self._recordings, daemon=True)
        self.closing = threading.Event()
        self.closed = False
        self.backups = ThreadPoolExecutor(max_workers=1)

    def start(self):
        self.http.start()
        self.worker.start()

    def info(self):
        return {"permissions": self.permissions(), "shortcuts": self.shortcuts}

    def settings(self, action, data):
        if action == "settings":
            return {
                "values": self.preferences.values,
                "defaults": DEFAULTS,
                "modifiers": list(MODIFIERS),
                "version": VERSION,
                "welcome": not self.welcome.exists(),
                "resume": self.interrupted,
                "dismissed": self.dismissed,
            }
        if action == "configure":
            self.configure(validate(data))
        elif action == "welcomed":
            atomic_json(self.welcome, True)
        elif action == "dismiss":
            pid = data["id"]
            project = self.server.library.read(pid)
            if pid == self.interrupted:
                self.editing(None)
            if project.get("recovered") and pid not in self.dismissed:
                updated = [*self.dismissed[-99:], pid]
                atomic_json(self.dismissals, updated)
                self.dismissed = updated
        elif action == "updates":
            return check_update()
        elif action == "external":
            self.events.put(("external", LINKS[data["link"]]))
        else:
            raise ValueError("未知设置")
        return {"ok": True}

    def editing(self, pid):
        if pid:
            atomic_json(self.session, pid)
        else:
            self.session.unlink(missing_ok=True)
        self.interrupted = None

    def permission(self, kind):
        if kind not in ("accessibility", "screen"):
            raise ValueError("未知权限")
        self.events.put(("permission", kind))

    @property
    def current(self):
        job = self.server.job
        return job if job and not job.state.get("done") else None

    def action(self, name):
        job = self.current
        if name == "record":
            if not job:
                self.server.recording(
                    None,
                    "record",
                    {"title": datetime.now().strftime("操作指南 %m-%d %H.%M")},
                    native=True,
                )
                return
            name = "stop"
        if not job or job.stop.is_set() or job.state.get("finishing"):
            return
        if name in ("pause", "undo") and (
            "elapsed" not in job.state or (name == "undo" and not job.state["count"])
        ):
            return
        self.server.recording(job.pid, name, {"job": job.key})

    def _recordings(self):
        while True:
            self.server.pending.wait()
            self.server.pending.clear()
            job = self.server.job
            if self.closing.is_set():
                return
            if not job or job.state.get("done"):
                continue
            job.run(self.server.library, lambda _: None)
            if self.closing.is_set():
                return
            if not job.native:
                # Wake the existing page. Its completion handler also updates
                # the editor's undo stack after recording additional steps.
                self.events.put(("restore", None))
            else:
                if "error" in job.state:
                    self.events.put(("error", job.state["error"]))
                elif job.state.get("id"):
                    self.events.put(("edit", job.pid))
                else:
                    self.events.put(("restore", None))

    def write_backup(self, pid, revision, destination):
        def write():
            path = Path(destination)
            temp = None
            try:
                data = backup(self.server.library, pid, revision)
                with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                    temp = Path(stream.name)
                    stream.write(data)
                os.replace(temp, path)
            except (OSError, ValueError) as exc:
                self.events.put(("warning", str(exc)))
            finally:
                if temp:
                    temp.unlink(missing_ok=True)

        self.backups.submit(write)

    def request_close(self):
        with self.server.lock:
            self.server.closing = True
            self.closing.set()
            if self.current:
                self.server.job.stop.set()
            self.server.pending.set()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.request_close()
        if self.worker.is_alive():
            self.worker.join()
        if self.http.is_alive():
            self.server.shutdown()
            self.http.join()
        self.server.server_close()
        self.backups.shutdown()
        self.server.library.close()
        if not self.interrupted:
            self.session.unlink(missing_ok=True)
