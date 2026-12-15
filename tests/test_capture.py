from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from clickdoc import recorder
from clickdoc.recorder import Recorder
from clickdoc.screen import clip_window


@pytest.fixture
def session(tmp_path, monkeypatch):
    target = recorder.Window(21, 5, "App", "Start", -100, 10, 600, 400)
    front = Mock(return_value=target)
    monkeypatch.setattr(recorder, "active_window", front)
    source = Mock(
        return_value=(target, Mock(return_value=Image.new("RGB", (1200, 800), "red")))
    )
    monkeypatch.setattr(recorder, "read_window", source)
    return Recorder(target, tmp_path), front, source


def test_select_latest_complete_frame_before_click(session, monkeypatch):
    r, front, source = session
    clock = Mock(side_effect=[1, 1.2, 1.4])
    monkeypatch.setattr(recorder, "monotonic", clock)
    for color in ("green", "blue", "yellow"):
        source.return_value = (
            r.target,
            Mock(return_value=Image.new("RGB", (1200, 800), color)),
        )
        r.sample(None)
    assert len(r.frames) == 2 and not list(r.directory.iterdir())
    front.return_value = replace(r.target, title="New page")
    assert r.capture(None, 10, 50, 1.3)
    assert source.call_count == 3
    c = r.captures[0]
    assert (c.x, c.y, c.window_name) == (220, 80, "Start")
    with Image.open(c.raw) as im:
        assert im.getpixel((0, 0)) == (0, 0, 255)
    assert not r.frames


@pytest.mark.parametrize("reason", ["stale", "move", "pause", "switch", "disabled"])
def test_buffer_invalidated(session, monkeypatch, reason):
    r, front, source = session
    monkeypatch.setattr(recorder, "monotonic", lambda: 1)
    if reason == "disabled":
        r.pre_click = False
    r.sample(None)
    if reason == "move":
        front.return_value = replace(r.target, left=0)
    elif reason == "pause":
        r.toggle_pause()
        assert not r.frames
        r.sample(None)
        assert not r.frames
        r.toggle_pause()
    elif reason == "switch":
        front.return_value = replace(r.target, id=2)
        r.sample(None)
        assert not r.frames
        front.return_value = r.target
    elif reason == "disabled":
        source.assert_not_called()
    source.return_value = (front.return_value, lambda: Image.new("RGB", (1200, 800), "blue"))
    assert r.capture(None, 100, 100, 2 if reason == "stale" else 1.2)
    assert "即时" in r.status
    with Image.open(r.captures[-1].raw) as image:
        assert image.getpixel((1, 1)) == (0, 0, 255)


def test_dedup_uses_context_and_manual_bypass(session):
    r, _front, source = session
    assert r.capture(None, 100, 100, 0)
    assert not r.capture(None, 101, 101, 1)
    assert "重复" in r.status
    assert r.capture(None, 150, 100, 2)
    source.return_value[1].return_value.paste("green", (490, 170, 510, 190))
    assert r.capture(None, 150, 100, 3)
    assert not r.capture(None, 150, 100, 4)
    assert r.capture(None, 150, 100, 4.1, manual=True)
    assert r.capture(None, 150, 100, 4.2, manual=True)
    last = r.captures[-1].raw
    assert last.exists()
    r.undo()
    assert not last.exists()
    assert r.capture(None, 150, 100, 4.3)
    assert r.captures[-1].raw == last
    r.dedup = False
    assert r.capture(None, 150, 100, 5.3)


def test_clipping_and_coordinate_offset(tmp_path, monkeypatch):
    target = recorder.Window(1, 2, "Demo", "Demo", -120, -10, 600, 300)
    desktop = {"left": 0, "top": 0, "width": 1920, "height": 1080}
    assert clip_window(replace(target, left=-700), desktop) is None
    monkeypatch.setattr(recorder, "active_window", lambda p: target)
    grab = Mock(return_value=SimpleNamespace(size=(960, 580), bgra=bytes(960 * 580 * 4)))
    screen = SimpleNamespace(monitors=[desktop], grab=grab)
    r = Recorder(target, tmp_path)
    assert r.capture(screen, 80, 100, 0)
    grab.assert_called_once_with({"left": 0, "top": 0, "width": 480, "height": 290})
    assert (r.captures[0].x, r.captures[0].y) == (160, 200)
