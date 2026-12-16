"""Exercise menu commands without system hooks, permissions or a real screen."""

import json
import sys
import threading
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from PIL import Image

from clickdoc.desktop import Desktop
from clickdoc.projects import Conflict, Library
from clickdoc.recorder import Capture
from clickdoc.reviewer import library
from clickdoc.reviewer.library import Recording
from clickdoc.window import Window


@pytest.fixture
def desktop(tmp_path):
    host = Desktop(Library(tmp_path / "library"))
    try:
        yield host
    finally:
        host.close()


def test_countdown_waits_for_dismissal(monkeypatch):
    job = Recording(None, {}, embedded=True)
    ticks = []
    monkeypatch.setattr(job.stop, "wait", lambda seconds: False)

    def dismiss(timeout):
        assert "countdown" not in job.state
        ticks.append("hidden")
        return True

    monkeypatch.setattr(job.countdown_hidden, "wait", dismiss)
    assert job.count_down(lambda _: ticks.append(job.state["countdown"]))
    assert ticks == [5, 4, 3, 2, 1, "hidden"]
    monkeypatch.setattr(job.countdown_hidden, "wait", lambda timeout: False)
    with pytest.raises(RuntimeError, match="倒计时窗口未能关闭"):
        job.count_down(lambda _: None)


def test_cancel_during_countdown():
    job = Recording(None, {}, native=True)
    assert not job.count_down(lambda _: job.stop.set())
    assert "countdown" not in job.state


def test_menu_recording_lifetime(desktop, monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "pynput", SimpleNamespace(mouse=None))
    monkeypatch.setattr(library, "prepare_desktop", lambda: None)
    monkeypatch.setattr(
        library, "active_window", lambda: Window(1, 2, "Example", "", 0, 0, 640, 400)
    )
    started = threading.Event()

    def simulate(self, report, stop):
        assert not self.auto_title
        raw = tmp_path / "example.png"
        Image.new("RGB", (640, 400)).save(raw)
        self.captures.append(Capture(raw, 160, 100, 1, "Example"))
        self.on_status("00:01", 1, False)
        started.set()
        assert desktop.current.stop.wait(5) and stop()

    monkeypatch.setattr(library.Recorder, "run", simulate)
    desktop.action("record")
    job = desktop.current
    job.last_poll -= 40
    assert job.native and not job.stopped()
    web = Recording(None, {})
    web.last_poll -= 40
    assert web.stopped()
    with pytest.raises(Conflict):
        desktop.server.recording(None, "record", {"title": "second"})
    desktop.action("pause")
    assert job.controls.empty()
    countdown = []
    wait = job.stop.wait

    def fast(seconds):
        if seconds == 1:
            countdown.append(job.state["countdown"])
            return False
        return wait(seconds)

    monkeypatch.setattr(job.stop, "wait", fast)
    desktop.start()
    assert started.wait(3)
    assert countdown == [3, 2, 1]
    desktop.action("pause")
    desktop.action("undo")
    assert [job.controls.get_nowait(), job.controls.get_nowait()] == ["pause", "undo"]
    desktop.action("record")
    kind, pid = desktop.events.get(timeout=5)
    assert kind == "edit" and pid == job.pid
    assert desktop.server.library.summaries()[0]["count"] == 1
    step = desktop.server.library.read(pid)["draft"]["doc"]["steps"][0]
    assert step["title"] == "" and step["view"] == "full"
    assert desktop.current is None


def test_close_during_recording(desktop, monkeypatch):
    started = threading.Event()

    def run(self, lib, report):
        started.set()
        self.state = {"done": self.stop.wait(5)}

    monkeypatch.setattr(Recording, "run", run)
    desktop.start()
    desktop.action("record")
    assert started.wait(2)
    desktop.close()
    assert desktop.server.job.state["done"]
    assert not desktop.worker.is_alive() and not desktop.http.is_alive()
    assert desktop.events.empty()
    with pytest.raises(Conflict):
        desktop.action("record")


def test_permission_routes(desktop):
    desktop.permissions = lambda: {"accessibility": True, "screen": False}
    desktop.start()
    base = desktop.server.url
    with urlopen(base + "desktop", timeout=3) as response:
        assert json.load(response) == desktop.info()

    def post(kind, origin):
        req = Request(
            base + "permission",
            json.dumps({"kind": kind}).encode(),
            {"Content-Type": "application/json", "Origin": origin},
        )
        with urlopen(req, timeout=3) as response:
            return json.load(response)

    origin = "http://" + desktop.server.host
    with pytest.raises(HTTPError) as err:
        post("screen", "https://example.org")
    assert err.value.code == 403
    with pytest.raises(HTTPError) as err:
        post("unknown", origin)
    assert err.value.code == 400
    assert post("screen", origin)["ok"]
    assert desktop.events.get_nowait() == ("permission", "screen")


def test_launch_without_dns(monkeypatch, tmp_path):
    import socket

    def blocked(*args):
        pytest.fail("Loopback server attempted a DNS lookup")

    monkeypatch.setattr(socket, "getfqdn", blocked)
    monkeypatch.setattr(socket, "gethostbyaddr", blocked)
    host = Desktop(Library(tmp_path / "private"))
    try:
        assert host.server.server_name == "127.0.0.1"
        assert host.server.server_port > 0
    finally:
        host.close()


def test_hidden_webview_keeps_recording_until_stopped(desktop, monkeypatch):
    started = threading.Event()

    def run(job, library, report):
        job.last_poll -= 120
        started.set()
        job.stop.wait(4)
        job.state = {"done": True}

    monkeypatch.setattr(Recording, "run", run)
    desktop.start()
    desktop.server.recording(None, "record", {"title": "Window"})
    assert started.wait(2)
    assert not desktop.current.stopped()
    desktop.action("record")
    assert desktop.events.get(timeout=3) == ("restore", None)


def test_backup_uses_native_destination(desktop, tmp_path):
    from zipfile import ZipFile

    pid = desktop.server.library.create("示例")
    revision = desktop.server.library.read(pid)["draft"]["revision"]
    desktop.start()
    req = Request(
        desktop.server.url + f"p/{pid}/savebackup",
        json.dumps({"revision": revision}).encode(),
        {"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=3) as response:
        assert json.load(response) == {"ok": True}
    assert desktop.events.get_nowait() == ("backup", (pid, revision))
    destination = tmp_path / "测试备份.clickdoc"
    desktop.write_backup(pid, revision, destination)
    desktop.close()
    with ZipFile(destination) as archive:
        assert json.loads(archive.read("project.json"))["draft"]["doc"]["title"] == "示例"


def test_failed_backup_preserves_file(desktop, tmp_path):
    destination = tmp_path / "existing.clickdoc"
    destination.write_bytes(b"original")
    desktop.write_backup("0" * 12, 1, destination)
    desktop.close()
    assert desktop.events.get_nowait()[0] == "warning"
    assert destination.read_bytes() == b"original"


def test_appearance_persists_across_ports_and_is_not_part_of_a_project(desktop):
    lib = desktop.server.library
    pid = lib.create("Example")
    original = lib.read(pid)
    desktop.start()
    url = desktop.server.url + "p/" + pid + "/"

    def update(mode):
        request = Request(
            url + "appearance",
            json.dumps({"mode": mode}).encode(),
            {"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=3) as response:
            return json.load(response)

    with pytest.raises(HTTPError) as error:
        update("unsupported")
    assert error.value.code == 400
    assert update("dark") == {"mode": "dark"}
    assert desktop.events.get(timeout=2) == ("appearance", "dark")
    for address in (url, desktop.server.url):
        with urlopen(address, timeout=3) as response:
            assert b'data-appearance="dark"' in response.read()
    with library.LibraryServer(lib) as other:
        assert other.appearance == "dark"
    assert lib.read(pid) == original
    assert update("system") == {"mode": "system"}


def test_malformed_appearance_falls_back_to_system(tmp_path):
    lib = Library(tmp_path / "private")
    (lib.root / "appearance.json").write_text("incomplete", encoding="utf-8")
    with library.LibraryServer(lib) as server:
        assert server.appearance == "system"
    lib.close()
