"""Exercise preferences and recovery without recording or contacting GitHub."""

import io
import json
import os
import subprocess
import sys
from copy import deepcopy
from unittest.mock import Mock

import pytest

from clickdoc import updates
from clickdoc.desktop import Desktop
from clickdoc.mac_shortcuts import CODES, Shortcuts
from clickdoc.preferences import DEFAULTS, Preferences, validate
from clickdoc.projects import Library


def test_settings_persist_and_apply_to_new_work_only(tmp_path, captures):
    host = Desktop(Library(tmp_path))
    lib = host.server.library
    try:
        original = lib.create("原项目", captures[:1])
        before = lib.read(original)["draft"]["doc"]
        new = {
            **DEFAULTS,
            "quick": 8,
            "debounce": 0.3,
            "autoTitle": True,
            "floating": False,
            "template": "professional",
            "quality": 85,
            "formats": ["pdf"],
            "ring": 125,
            "color": "#2563eb",
        }
        host.settings("configure", new)
        assert Preferences(tmp_path).values == new
        assert lib.read(original)["draft"]["doc"] == before
        lib.insert(original, captures[1:2], 1, 1)
        changed = lib.read(original)["draft"]["doc"]
        assert changed["steps"][1]["edits"]["ring"] == 125
        assert changed["steps"][0] == before["steps"][0]
        doc = lib.read(lib.create("新项目", captures))["draft"]["doc"]
        assert doc["steps"][0]["edits"]["ringColor"] == "#2563eb"
        assert doc["publication"] == {
            "template": "professional",
            "quality": 85,
            "formats": ["pdf"],
        }
        host.action("record")
        assert host.current.countdown_seconds == 8
        assert host.current.params["autoTitle"] and not host.current.params["floating"]
        assert host.current.params["debounce"] == 0.3
    finally:
        host.close()


@pytest.mark.parametrize(
    "changes",
    [
        {"stroke": 3.0},
        {"quick": 1},
        {"countdown": 10.0},
        {"debounce": False},
        {"formats": []},
        {"color": "invalid"},
        {"ring": 0},
        {"enabled": 1},
        {"keys": {"undo": "⌘A"}},
    ],
)
def test_invalid_preferences_are_not_written(tmp_path, changes):
    prefs = Preferences(tmp_path)
    with pytest.raises(ValueError):
        prefs.save({**DEFAULTS, **changes})
    assert not prefs.path.exists()


def test_shortcut_conflicts(monkeypatch):
    data = deepcopy(DEFAULTS)
    data["keys"]["undo"] = data["keys"]["record"]
    with pytest.raises(ValueError, match="重复"):
        validate(data)
    hot = object.__new__(Shortcuts)
    hot.api = Mock()
    hot.registrations = {}
    hot.target = None
    hot.held = set()
    hot.keys = DEFAULTS["keys"]
    hot.api.RegisterEventHotKey.side_effect = lambda code, *args: (
        -1 if code == CODES["J"] else 0
    )
    with pytest.raises(ValueError, match="已被占用"):
        hot.configure({**hot.keys, "pause": "⌥⌘J"}, True)
    assert hot.keys == DEFAULTS["keys"]
    hot.configure({**hot.keys, "undo": "⌥⌘K"}, True)
    assert list(hot.registrations) == ["record"]
    assert not hot.sync(True, True)
    assert any(
        call.args[:2] == (CODES["K"], 2304)
        for call in hot.api.RegisterEventHotKey.call_args_list
    )
    hot.sync(False, False)
    assert not hot.registrations


def test_resume_after_interrupted_desktop_edit(tmp_path):
    library = Library(tmp_path)
    pid = library.create("草稿")
    script = """
from clickdoc.desktop import Desktop
from clickdoc.projects import Library
import os, sys
from pathlib import Path
host=Desktop(Library(Path(sys.argv[1])))
pid=sys.argv[2]
host.editing(pid)
host.server.library.rename(pid,"最后一次自动保存",1)
os._exit(19)
"""
    child = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path), pid],
        env={**os.environ, "PYTHONUTF8": "1"},
        check=False,
    )
    assert child.returncode == 19
    host = Desktop(library)
    try:
        assert host.settings("settings", {})["resume"] == pid
        assert library.read(pid)["draft"]["doc"]["title"] == "最后一次自动保存"
        host.editing(pid)
    finally:
        host.close()
    assert not host.session.exists()


@pytest.mark.parametrize(
    ("tag", "newer"), [("v0.3.0", False), ("v0.5.0", True), ("0.5.1", True)]
)
def test_updates_are_explicit_and_send_no_project_data(monkeypatch, tag, newer):
    client = Mock(return_value=io.BytesIO(json.dumps({"tag_name": tag}).encode()))
    monkeypatch.setattr(updates, "urlopen", client)
    monkeypatch.setattr(updates, "VERSION", "0.5.0rc7")
    host = Desktop(Library())
    try:
        host.settings("settings", {})
        client.assert_not_called()
        assert host.settings("updates", {}) == {"tag": tag, "newer": newer}
        request = client.call_args.args[0]
        assert (
            request.full_url
            == "https://api.github.com/repos/HeyNickHu/clickdoc/releases/latest"
        )
        assert request.data is None and "Authorization" not in request.headers
        with pytest.raises(KeyError):
            host.settings("external", {"link": "file:///tmp"})
        assert host.events.empty()
    finally:
        host.close()


def test_update_failure(monkeypatch):
    monkeypatch.setattr(updates, "urlopen", Mock(side_effect=TimeoutError))
    with pytest.raises(ValueError, match="网络"):
        updates.check_update()
    monkeypatch.setattr(
        updates, "urlopen", Mock(return_value=io.BytesIO(b'{"tag_name":"<b>unsafe"}'))
    )
    with pytest.raises(ValueError):
        updates.check_update()
