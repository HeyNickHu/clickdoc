import io
import json
from copy import deepcopy
from dataclasses import replace
from queue import Queue
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from zipfile import ZipFile

import pytest
from PIL import Image
from typer.testing import CliRunner

from clickdoc import cli
from clickdoc.archive import backup, restore
from clickdoc.editing import MASK, parse_edits, render
from clickdoc.preflight import inspect_steps
from clickdoc.projects import Library
from clickdoc.publication import Publication
from clickdoc.recorder import Recorder
from clickdoc.sources import SourcePicker, region
from clickdoc.window import Window

LENS = {"kind": "lens", "listNo": 1, "source": [10, 10, 50, 50], "points": [80, 80, 160, 160]}


def test_lens_never_reveals_hidden_masks_or_cropped_pixels():
    source = Image.new("RGB", (200, 200), "yellow")
    mark = {"kind": "mask", "points": [10, 10, 30, 30], "hidden": True}
    recipe = {"marks": [LENS, mark], "ring": 0, "ringIndex": 0}

    def pixels():
        edits = parse_edits(recipe, source.size)
        return render(source, edits, 90, 90, 1, 1, False)

    masked = Image.new("RGB", (1, 1), MASK).getpixel((0, 0))
    result = pixels()
    assert result.getpixel((100, 100)) == masked
    assert result.getpixel((140, 140)) == (255, 255, 0)
    recipe.update(crop=[30, 30, 190, 190], marks=[LENS])
    assert pixels().getpixel((70, 70)) == masked
    with pytest.raises(ValueError):
        parse_edits({"marks": [dict(LENS, source=[10, 10, 300, 500])]}, source.size)


def test_backup_round_trip_and_cover(tmp_path, captures):
    lib = Library()
    cap = replace(captures[0], suggestion="点击「保存」")
    pid = lib.create("原项目", [cap], output=tmp_path / "private")
    draft = lib.read(pid)["draft"]
    doc = draft["doc"]
    doc["publication"] = {
        "coverTitle": "<封面>",
        "align": "center",
        "background": "#113355",
        "formats": ["markdown", "html", "pdf"],
    }
    assert doc["steps"][0]["title"] == cap.suggestion
    doc["steps"][0]["edits"]["marks"] = [LENS]
    doc["steps"].append(dict(deepcopy(doc["steps"][0]), id=1))
    draft.update(revision=2)
    lib.save(pid, draft, 1)
    archive = tmp_path / "指南.clickdoc"
    runner = CliRunner()
    assert runner.invoke(cli.app, ["backup", pid, "-o", str(archive)]).exit_code == 0
    assert runner.invoke(cli.app, ["backup", pid, "-o", str(archive)]).exit_code == 1
    with ZipFile(archive) as package:
        assert len(package.namelist()) == 2
        assert set(json.loads(package.read("project.json"))) == {"assets", "schema", "draft"}
    assert runner.invoke(cli.app, ["restore", str(archive)]).exit_code == 0
    copied = next(item["id"] for item in lib.summaries() if item["id"] != pid)
    assert lib.read(copied)["draft"]["doc"] == doc
    assert lib.read(copied)["output"] != lib.read(pid)["output"]
    lib.delete(pid, 2)
    dest = lib.export(copied, tmp_path / "dest")
    html = (dest / "guide.html").read_text(encoding="utf-8")
    assert "text-align:center;background:#113355" in html and "&lt;封面&gt;" in html
    assert (dest / "README.md").read_text(encoding="utf-8").startswith("# &lt;封面&gt;")
    assert (dest / "guide.pdf").read_bytes().startswith(b"%PDF")


@pytest.mark.parametrize("problem", ["path", "incomplete", "corrupt", "invalid"])
def test_restore_invalid_rolls_back(captures, problem):
    lib = Library()
    pid = lib.create("原稿", captures)
    buf = io.BytesIO()
    with ZipFile(io.BytesIO(backup(lib, pid))) as source, ZipFile(buf, "w") as dest:
        for name in source.namelist():
            body = source.read(name)
            if name.endswith(".png"):
                if problem == "incomplete":
                    continue
                if problem == "corrupt":
                    body = b"bad"
            elif problem == "invalid":
                data = json.loads(body)
                data["draft"]["active"] = 123456
                body = json.dumps(data).encode()
            dest.writestr(name, body)
        if problem == "path":
            dest.writestr("../x", b"bad")
    with pytest.raises(ValueError):
        restore(lib, buf.getvalue())
    assert list(lib.projects.iterdir()) == [lib.folder(pid)]


def test_preflight(captures):
    item = {
        "id": 0,
        "title": "",
        "description": "",
        "edits": {"marks": [{"kind": "arrow", "points": [1, 2, 1, 2]}]},
    }
    captures[1].raw.write_bytes(captures[0].raw.read_bytes())
    captures[2].raw.unlink()
    doc = {"steps": [dict(item, id=n) for n in range(3)]}
    issues = inspect_steps(doc, captures)
    assert [i["step"] for i in issues if i.get("block")] == [3]
    assert any("相同截图" in i["message"] and i["step"] == 2 for i in issues)
    assert any("箭头" in i["message"] for i in issues)
    assert any("Step 1" in i["message"] for i in issues)


@pytest.mark.parametrize("data", [{"background": "#f00;url(test)"}, {"align": "justify;"}])
def test_cover_options(data):
    with pytest.raises(ValueError):
        Publication.parse(data)


def test_region_and_controls(tmp_path):
    monitor = Window(-2, 0, "Monitor", "", -1280, 0, 1280, 800)
    box = [30, 50, 430, 300]
    target = region(monitor, box)
    assert target.bounds == {"left": -1250, "top": 50, "width": 400, "height": 250}
    with pytest.raises(ValueError):
        region(monitor, [-1, 1, 100, 100])
    picker = SourcePicker()
    picker.choices["k"] = (float("inf"), "region", monitor)
    assert picker.resolve({"source": "k", "box": box}) == target
    with pytest.raises(ValueError):
        picker.resolve({"source": "expired"})
    session = Recorder(target, tmp_path, auto_title=True)
    session.bar = SimpleNamespace(bounds=(-1160, 90, 100, 30), hide_for_shot=False)
    frame = (target, lambda: Image.new("RGB", (800, 500)))
    with (
        patch("clickdoc.recorder.read_window", return_value=frame) as read,
        patch("clickdoc.recorder.active_window", side_effect=AssertionError),
        patch("clickdoc.recorder.button_title", return_value="点击「开始」"),
    ):
        assert not session.capture(1, -1111, 100, 1)
        assert not session.capture(1, -1280, 20, 2)
        read.assert_not_called()
        assert session.capture(1, -1200, 80, 3)
        read.assert_called_once_with(1, target)
        cap = session.captures[0]
        assert (cap.x, cap.y, cap.scale, cap.suggestion) == (100, 60, 2, "点击「开始」")


def test_recording_control_queue(monkeypatch, tmp_path):
    import sys
    from contextlib import nullcontext

    controls = Queue()
    updates = []
    for command in ("undo", "pause", "pause", "stop"):
        controls.put(command)
    listener = SimpleNamespace(is_alive=lambda: True)
    mouse = SimpleNamespace(Listener=lambda **kwargs: nullcontext(listener))
    monkeypatch.setitem(sys.modules, "pynput", SimpleNamespace(mouse=mouse))
    runner = Recorder(
        Window(10, 10, "App", "", 0, 0, 30, 30),
        tmp_path,
        pre_click=False,
        controls=controls,
        on_status=lambda *state: updates.append(state),
    )
    with (
        patch("clickdoc.recorder.open_screen", return_value=nullcontext(None)),
        patch("clickdoc.recorder._pause_requested", return_value=False),
    ):
        runner.run(lambda _: None)
    assert [u[-1] for u in updates] == [False, False, True, False]


@pytest.mark.parametrize("enabled", [True, False])
def test_new_click_title_in_project(tmp_path, enabled):
    target = Window(5, 8, "App", "private", -700, 30, 500, 300)
    session = Recorder(target, tmp_path, auto_title=enabled)
    frame = (target, lambda: Image.new("RGB", (1000, 600)))
    with (
        patch("clickdoc.recorder.read_window", return_value=frame),
        patch("clickdoc.recorder.active_window", return_value=target),
        patch("clickdoc.recorder.button_title", side_effect=RuntimeError) as ax,
    ):
        assert session.capture(None, -205, 45, 1)
        assert ax.called == enabled
        assert "点击窗口" not in session.status
        assert session.capture(None, -205, 45, 2, manual=True)
    lib = Library()
    pid = lib.create("测试", session.captures)
    steps = lib.read(pid)["draft"]["doc"]["steps"]
    assert [s["title"] for s in steps] == ["", ""]
    assert [s["view"] for s in steps] == ["full", "full"]


def test_panel_stop_consumed_once_and_worker_reaped():
    from clickdoc import toolbar

    with (
        patch("multiprocessing.Pipe") as pipe,
        patch("clickdoc.toolbar.subprocess.Popen") as popen,
    ):
        channel = MagicMock()
        pipe.return_value = channel, MagicMock()
        channel.poll.side_effect = [True, True, True]
        bounds = (10, 20, 344, 46)
        channel.recv.side_effect = [bounds, "pause", "stop"]
        events = []
        control = toolbar.MacControls(events.append)
        assert control.bounds == bounds
        control.update("00:01", 3, False)
        control.update("00:02", 3, True)
        control.close()
        assert events == ["pause", "stop"]
        channel.close.assert_called_once()
        popen.return_value.wait.assert_called_once()


def test_restore_corrupt_compressed_project_is_recoverable(captures, monkeypatch):
    import zlib

    lib = Library()
    pid = lib.create("demo", captures)
    data = backup(lib, pid)
    original = ZipFile.read

    def read(self, name, *args, **kwargs):
        if name.endswith(".png"):
            raise zlib.error("damaged compressed data")
        return original(self, name, *args, **kwargs)

    monkeypatch.setattr(ZipFile, "read", read)
    with pytest.raises(ValueError, match="项目包损坏"):
        restore(lib, data)
    assert list(lib.projects.iterdir()) == [lib.folder(pid)]
