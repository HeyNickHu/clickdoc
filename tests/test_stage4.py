import os
import subprocess
import sys
from unittest.mock import patch

import pytest
from PIL import Image

from clickdoc.projects import Conflict, Library
from clickdoc.recorder import Recorder
from clickdoc.recovery import recording_workspace
from clickdoc.window import Window


def test_interrupted_session_is_recovered_only_after_exit(tmp_path):
    lib = Library()
    code = """
from clickdoc.projects import Library
from clickdoc.recorder import Capture
from clickdoc.recovery import recording_workspace
from PIL import Image
import sys
with recording_workspace(Library(),'录制恢复') as (folder,save):
    raw=folder/('a'*32+'.png')
    Image.new('RGB',(320,180),'white').save(raw)
    save([Capture(raw,12,34,1,'demo',suggestion='点击保存')])
    print('ready',flush=True)
    sys.stdin.readline()
"""
    child = subprocess.Popen(
        [sys.executable, "-c", code],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env={**os.environ, "CLICKDOC_HOME": str(lib.root)},
    )
    try:
        assert child.stdout.readline().strip() == b"ready"
        assert not lib.summaries()
    finally:
        child.kill()
        child.wait()
    (recovered,) = Library().summaries()
    assert recovered["recovered"] and recovered["count"] == 1
    assert len(lib.summaries()) == 1
    assert "点击保存" in (
        lib.export(recovered["id"], tmp_path / "share") / "README.md"
    ).read_text(encoding="utf-8")


def test_undo_excludes_last_capture_and_temporary_never_recovers():
    lib = Library()
    target = Window(1, 1, "App", "Demo", 0, 0, 100, 100)
    with pytest.raises(RuntimeError), recording_workspace(lib, "测试") as (path, save):
        r = Recorder(target, path, checkpoint=save)
        with (
            patch(
                "clickdoc.recorder.read_window",
                return_value=(target, lambda: Image.new("RGB", (100, 100))),
            ),
            patch("clickdoc.recorder.active_window", return_value=target),
        ):
            assert r.capture(None, 12, 23, 1)
            assert r.capture(None, 40, 60, 3)
            r.undo()
            raise RuntimeError("模拟监听中断")
    (p,) = lib.summaries()
    assert p["count"] == 1
    assert len(list(lib.folder(p["id"]).rglob("*.png"))) == 1
    with recording_workspace(None, "临时录制") as (path, save):
        assert save is None
        (path / "private").touch()
    assert not path.exists() and lib.summaries() == [p]


def test_rollback_trash_and_purge(captures):
    lib = Library()
    pid = lib.create("历史", captures)
    draft = lib.read(pid)["draft"]
    draft["doc"]["steps"].pop()
    draft.update(revision=2)
    lib.save(pid, draft, 1)
    lib.close()
    lib = Library()
    with pytest.raises(Conflict):
        lib.rollback(pid, 1)
    lib.rollback(pid, 2)
    assert len(lib.read(pid, 3)["assets"]) == 3
    lib.rollback(pid, 3)
    assert len(lib.read(pid, 4)["assets"]) == 2
    lib.delete(pid, 4)
    assert not lib.summaries()
    assert lib.summaries(deleted=True)[0]["id"] == pid
    lib.undelete(pid, 4)
    assert lib.read(pid, 5)["draft"]["doc"] == draft["doc"]
    lib.delete(pid, 5)
    lib.undelete(pid, 5, purge=True)
    assert not lib.summaries(deleted=True)
    assert not (lib.trash / pid).exists()


def test_invalid_json_falls_back_to_previous(captures):
    lib = Library()
    pid = lib.create("有效草稿", captures)
    lib.rename(pid, "最新", 1)
    (lib.folder(pid) / "project.json").write_bytes(b"{")
    (recovered,) = lib.summaries()
    assert recovered["recovered"] and recovered["title"] == "有效草稿"
    lib.rename(pid, "已恢复", recovered["revision"])
    assert lib.read(pid)["draft"]["doc"]["title"] == "已恢复"


def test_repeat_export_keeps_other_files_and_protects_external_changes(tmp_path, captures):
    lib = Library()
    pid = lib.create("第一版", captures, output=tmp_path / "share")
    folder = lib.export(pid)
    (folder / "other.txt").write_bytes(b"private")
    lib.rename(pid, "第二版", 1)
    assert lib.export_plan(pid, folder)["replace"]
    lib.export(pid, overwrite=True)
    assert (folder / "README.md").read_text(encoding="utf-8").startswith("# 第二版")
    assert (folder / "other.txt").read_bytes() == b"private"
    extra = folder / "assets" / "other"
    extra.write_bytes(b"original")
    assert not lib.export_plan(pid, folder).get("replace")
    with pytest.raises(FileExistsError):
        lib.export(pid, overwrite=True)
    assert extra.read_bytes() == b"original"
    extra.unlink()
    (folder / "guide.html").write_bytes(b"edited manually")
    with pytest.raises(FileExistsError):
        lib.export(pid, overwrite=True)
    assert (folder / "guide.html").read_bytes() == b"edited manually"


def test_overwrite_rolls_back_on_commit_error(tmp_path, captures):
    lib = Library()
    pid = lib.create("原稿", captures)
    dest = lib.export(pid, tmp_path / "guide")

    def contents():
        return {p.name: p.read_bytes() for p in dest.rglob("*") if p.is_file()}

    old = contents()
    lib.rename(pid, "新标题", 1)
    with patch.object(lib, "_write", side_effect=OSError("disk full")), pytest.raises(OSError):
        lib.export(pid, overwrite=True)
    assert contents() == old


@pytest.mark.parametrize("missing", [True, False])
def test_previous_draft_survives_trash_if_latest_broken(missing):
    lib = Library()
    pid = lib.create("保留版本")
    lib.rename(pid, "损坏的版本", 1)
    file = lib.folder(pid) / "project.json"
    if missing:
        file.unlink()
    else:
        file.write_bytes(b"{")
    lib.delete(pid, 2)
    (restored,) = lib.summaries(deleted=True)
    assert restored["recovered"] and restored["title"] == "保留版本"
    lib.undelete(pid, restored["revision"])
    assert lib.read(pid, 3)["draft"]["doc"]["title"] == "保留版本"


def test_independent_cover_and_long_description(captures):
    import io

    from clickdoc.exporter import Step
    from clickdoc.pdf import layout
    from clickdoc.publication import Publication

    out = io.BytesIO()
    Image.new("RGB", (720, 280), "yellow").save(out, "JPEG")
    pages, starts = layout(
        "长说明",
        [Step(captures[0], "阅读资料", "逐行核对内容。" * 1300)],
        Publication(cover=out.getvalue()),
    )
    assert starts == [2]
    assert pages[0].pictures[0][0].file == "assets/cover.jpg"
    assert len(pages) > 2
    for page in pages[2:]:
        assert any("步骤 01（续）" in line[2] for line in page.lines)
        assert all(line[1] >= 26 for line in page.lines)
