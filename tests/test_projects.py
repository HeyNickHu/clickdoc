import io
import json
from copy import deepcopy
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import pytest
from PIL import Image
from typer.testing import CliRunner

from clickdoc import cli
from clickdoc.projects import Conflict, Library, text_step
from clickdoc.recorder import View
from clickdoc.reviewer.library import LibraryServer


def test_restart_edit_reexport_and_cleanup(tmp_path, captures):
    lib = Library()
    pid = lib.create("指南", captures, View.BOTH, tmp_path / "share")
    original = lib.read(pid)
    draft = original["draft"]
    first = draft["doc"]["steps"][0]
    first.update(title="第一步", window="", point=[100, 70])
    first["edits"].update(
        crop=[10, 10, 160, 110],
        marks=[
            {"kind": "mask", "points": [15, 15, 45, 45], "listNo": 1},
            {"kind": "text", "points": [100, 32], "text": "示例", "listNo": 1},
        ],
    )
    note = text_step(5)
    note.update(title="提示", description="<script> & 测试")
    duplicate = deepcopy(first)
    duplicate.update(id=6, title="副本", view="full")
    draft["doc"]["steps"] = [note, first, duplicate]
    draft.update(revision=7, active=6)
    lib.save(pid, draft, 1)
    lib.close()
    # Retain originals referenced by the single rollback snapshot.
    assert len(list(lib.folder(pid).rglob("*.png"))) == 3
    for c in captures:
        c.raw.unlink()
    reopened = Library()
    assert reopened.read(pid)["draft"] == draft
    dest = reopened.export(pid)
    md = (dest / "README.md").read_text(encoding="utf-8")
    assert "## 1. 提示" in md and "step_01.png" not in md
    assert "窗口" not in md and "&lt;script&gt;" in md
    assert {x.name for x in (dest / "assets").iterdir()} == {
        "step_02.png",
        "step_02_focus.png",
        "step_03.png",
    }
    assert {x.name for x in dest.iterdir()} == {"README.md", "assets", "guide.html"}
    for path in (dest / "assets").iterdir():
        with Image.open(path) as im:
            assert im.size == (150, 100)
            assert im.getpixel((10, 10)) == (23, 28, 27)
    assert reopened.summaries()[0]["exported"]
    reopened.rename(pid, "新名称", 7)
    assert not reopened.summaries()[0]["exported"]
    other = reopened.export(pid)
    assert other == tmp_path / "share-02"
    assert "新名称" in (other / "README.md").read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        reopened.export(pid, dest)
    reopened.delete(pid, 8)
    assert not reopened.summaries()
    assert not lib.folder(pid).exists()
    assert (dest / "README.md").read_text(encoding="utf-8") == md


def test_conflicts_and_failed_write_keep_previous_draft(monkeypatch, captures):
    lib = Library()
    pid = lib.create("原版", captures)
    draft = lib.read(pid)["draft"]
    lib.rename(pid, "其他客户端", 1)
    draft["revision"] = 10
    with pytest.raises(Conflict):
        Library().save(pid, draft, 1)
    with pytest.raises(Conflict):
        lib.delete(pid, 1)
    with pytest.raises(Conflict):
        lib.export(pid, revision=1)
    original = lib.read(pid)
    draft["doc"]["steps"][0]["asset"] = "../../file"
    with pytest.raises(ValueError):
        lib.save(pid, draft, 2)
    draft = deepcopy(original["draft"])
    draft["revision"] = 3

    def disk_full(*args):
        raise OSError("磁盘已满")

    monkeypatch.setattr(Path, "replace", disk_full)
    with pytest.raises(OSError):
        lib.save(pid, draft, 2)
    assert lib.read(pid) == original
    assert {p.name for p in lib.folder(pid).iterdir()} == {
        "originals",
        "project.json",
        "previous.json",
    }


def test_import_rejects_invalid_files_and_strips_metadata(captures):
    lib = Library()
    pid = lib.create("项目")
    with pytest.raises(ValueError):
        lib.import_image(pid, b"invalid")
    buf = io.BytesIO()
    source = Image.new("RGBA", (50, 90), (0, 0, 0, 0))
    exif = Image.Exif()
    exif[0x010E] = "private"
    source.save(buf, format="PNG", exif=exif)
    result = lib.import_image(pid, buf.getvalue())
    assert result["geometry"] == {"width": 50, "height": 90, "scale": 1, "point": [25, 45]}
    item = result["step"]
    assert item["edits"]["ring"] == 0
    source = lib.sources(lib.read(pid))[item["asset"]]
    with Image.open(source.raw) as image:
        assert "exif" not in image.info
        assert image.getpixel((0, 0)) == (255, 255, 255)
    draft = lib.read(pid)["draft"]
    draft["doc"]["steps"] = [item]
    draft["revision"] = 2
    lib.save(pid, draft, 1)
    lib.insert(pid, captures, 0, 2)
    assert lib.read(pid)["draft"]["doc"]["steps"][3] == item
    lib.close()
    assert source.raw.is_file()


def test_project_path_isolation(tmp_path):
    lib = Library()
    pid = lib.create("项目")
    with pytest.raises(ValueError):
        lib.read("../escape")
    with pytest.raises(ValueError):
        lib.export(pid, lib.root / "share")
    with pytest.raises(ValueError):
        lib.export(pid, lib.projects / pid / "originals")
    with pytest.raises(ValueError):
        lib.insert(pid, [], 1, 1)


def test_cli_commands_and_text_only(tmp_path, monkeypatch):
    lib = Library()
    pid = lib.create("文本指南")
    cli_runner = CliRunner()
    calls = []
    monkeypatch.setattr(cli, "serve", lambda library, report, pid=None: calls.append(pid))
    assert cli_runner.invoke(cli.app, []).exit_code == 0
    assert cli_runner.invoke(cli.app, ["edit", pid]).exit_code == 0
    assert calls == [None, pid]
    assert pid in cli_runner.invoke(cli.app, ["list"]).output
    result = cli_runner.invoke(cli.app, ["export", pid, "-o", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "<img" not in (tmp_path / "guide.html").read_text(encoding="utf-8")
    assert not list(tmp_path.rglob("*.png"))
    assert cli_runner.invoke(cli.app, ["export", "invalid"]).exit_code == 1


def test_project_http_access_and_record_controls(captures, monkeypatch):
    lib = Library()
    pid = lib.create("example", captures)
    with LibraryServer(lib) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()

        def request(path, data=None, **headers):
            conn = HTTPConnection(server.host, timeout=5)
            body = json.dumps(data) if data is not None else None
            conn.request(
                "POST" if body else "GET",
                path,
                body,
                {"Content-Type": "application/json", **headers},
            )
            response = conn.getresponse()
            result = response.status, response.read()
            conn.close()
            return result

        try:
            url = server.prefix + f"p/{pid}/"
            monkeypatch.setattr("clickdoc.reviewer.delivery.choose_folder", lambda _: lib.root)
            assert request(url + "folder", {"output": "."})[0] == 400
            assert (
                request(url + "folder", {"output": "."}, Origin="https://example.org")[0] == 403
            )
            assert request("/projects")[0] == 404
            assert request(url + "data", Host="invalid")[0] == 404
            assert (
                request(url + "delete", {"revision": 1}, Origin="https://example.com")[0] == 403
            )
            assert request(url + "originals/anything.png")[0] == 404
            assert request(url + "draft", {})[0] in (400, 409)
            assert request(url + "record", {"position": 4, "revision": 1})[0] == 400
            params = {"position": 2, "revision": 1}
            assert request(url + "record", params)[0] == 200
            assert server.pending.is_set()
            assert request(url + "record", params)[0] == 409
            assert request(url + "stop", {"job": "stale"})[0] == 409
            assert not server.job.stopped()
            assert request(url + "stop", {"job": server.job.key})[0] == 200
            assert server.job.stopped()
            assert request(url + "cover")[0] == 200
            assert request(url + "data")[0] == 200
            assert request(url + "delete", {"revision": 1})[0] == 200
            assert request(url + "data")[0] == 400
        finally:
            server.shutdown()
            thread.join()


def test_last_step_can_be_removed_and_recorded_again(captures, tmp_path):
    lib = Library()
    pid = lib.create("删除测试", captures[:1])
    draft = lib.read(pid)["draft"]
    draft["doc"]["steps"].clear()
    draft.update(active=None, revision=2)
    lib.save(pid, draft, 1)
    lib.close()
    reopened = Library()
    assert reopened.read(pid)["draft"] == draft
    assert len(list(reopened.folder(pid).rglob("*.png"))) == 1
    assert reopened.summaries()[0]["previous"]
    with pytest.raises(ValueError, match="添加步骤"):
        reopened.export(pid, tmp_path / "empty")
    assert not (tmp_path / "empty").exists()
    restored = reopened.insert(pid, captures, 0, 2)
    assert restored["active"] == 0
    assert len(restored["doc"]["steps"]) == len(captures)


def test_duplicate_owns_only_referenced_images(tmp_path, captures):
    lib = Library()
    pid = lib.create("原项目", captures, output=tmp_path / "source")
    draft = lib.read(pid)["draft"]
    first = draft["doc"]["steps"][0]
    first["edits"].update(
        ringLocked=True,
        ringIndex=0,
        marks=[{"kind": "mask", "hidden": True, "listNo": 1, "points": [10, 20, 60, 40]}],
    )
    draft["doc"]["steps"] = [first, text_step(7), dict(first, id=8)]
    draft.update(active=8, revision=2)
    lib.save(pid, draft, 1)
    lib.export(pid)
    with pytest.raises(Conflict):
        lib.duplicate(pid, "过期", 1)
    assert len(lib.summaries()) == 1
    copy_id = lib.duplicate(pid, " 新版 ", 2)
    copy = lib.read(copy_id)
    assert copy["output"] != lib.read(pid)["output"]
    assert not copy["exported"] and lib.read(pid)["exported"]
    assert copy["draft"]["revision"] == 1 and copy["draft"]["active"] == 8
    assert copy["draft"]["doc"]["title"] == "新版"
    assert lib.read(pid)["draft"] == draft
    a, note, b = copy["draft"]["doc"]["steps"]
    assert a["asset"] == b["asset"] != first["asset"]
    assert note == text_step(7) and a["edits"] == first["edits"]
    assert len(list(lib.folder(copy_id).rglob("*.png"))) == 1
    lib.delete(pid, 2)
    lib.close()
    dest = Library().export(copy_id, tmp_path / "copy")
    with Image.open(dest / "assets" / "step_03.png") as png:
        assert png.getpixel((22, 30)) == (23, 28, 27)


def test_copy_empty_project():
    lib = Library()
    pid = lib.create("空白")
    lib.save(pid, {"doc": {"steps": [], "title": "空白"}, "active": None, "revision": 2}, 1)
    clone = lib.duplicate(pid, "", 2)
    assert lib.read(clone)["draft"] == {
        "doc": {"steps": [], "title": "空白 副本"},
        "active": None,
        "revision": 1,
    }
