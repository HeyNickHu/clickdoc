from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image

from clickdoc import recorder
from clickdoc import screen as screen_backend
from clickdoc.window import Window, _mac_window


def test_filter_debounce_pause_and_retina(tmp_path, monkeypatch):
    target = Window(3, 1, "Browser", "A", 0, 0, 100, 80)
    current = replace(target, title="B", left=-150, top=10)
    front = Mock(return_value=replace(current, id=4))
    monkeypatch.setattr(recorder, "active_window", front)
    screen = Mock(monitors=[{"left": -200, "top": 0, "width": 500, "height": 500}])
    screen.grab.return_value = SimpleNamespace(
        size=(200, 120), bgra=bytes([1, 2, 3, 255]) * 200 * 120
    )
    session = recorder.Recorder(target, tmp_path)
    assert not session.capture(screen, -125, 60, 1)
    front.return_value = current
    assert not session.capture(screen, -50, 60, 2)
    assert not session.capture(screen, -70, 90, 3)
    assert current.contains(-150, 10)
    screen.grab.assert_not_called()
    assert session.capture(screen, -125, 60, 4)
    screen.grab.assert_called_once_with(current.bounds)
    c = session.captures[0]
    assert (c.x, c.y, c.window_name) == (50, 75, "B")
    with Image.open(c.raw) as im:
        assert im.getpixel((0, 0)) == (3, 2, 1)
    assert not session.capture(screen, -125, 60, 4.79)
    session.paused = True
    assert not session.capture(screen, -125, 60, 5)
    session.paused = False
    front.side_effect = [current, replace(current, pid=2)]
    assert not session.capture(screen, -125, 60, 6)
    assert len(session.captures) == 1


def test_mac_system_layers_and_pid():
    window = {
        "kCGWindowNumber": 12,
        "kCGWindowOwnerPID": 3,
        "kCGWindowOwnerName": "App",
        "kCGWindowLayer": 0,
        "kCGWindowBounds": {"X": 0, "Y": 0, "Width": 200, "Height": 100},
    }
    dock = dict(window, kCGWindowLayer=20, kCGWindowOwnerName="程序坞")
    menu = dict(
        window, kCGWindowLayer=25, kCGWindowBounds={"X": 0, "Y": 0, "Width": 200, "Height": 20}
    )
    rows = [menu, dock, window]
    assert _mac_window(rows, 3, (10, 50)).id == 12
    assert _mac_window(rows, 3, (10, 10)) is None
    assert _mac_window(rows, 4, None) is None


def test_only_left_press_reaches_capture(monkeypatch, tmp_path):
    import sys
    from contextlib import nullcontext

    class Listener:
        def __init__(self, on_click):
            self.click = on_click

        def __enter__(self):
            self.click(10, 20, "right", True)
            self.click(11, 21, "left", False)
            self.click(12, 22, "left", True)
            return self

        def __exit__(self, *args):
            pass

        def is_alive(self):
            return True

    mouse = SimpleNamespace(Listener=Listener, Button=SimpleNamespace(left="left"))
    monkeypatch.setitem(sys.modules, "pynput", SimpleNamespace(mouse=mouse))
    monkeypatch.setattr(recorder, "open_screen", lambda region: nullcontext("screen"))
    monkeypatch.setattr(
        recorder, "_pause_requested", Mock(side_effect=[False, KeyboardInterrupt()])
    )
    session = recorder.Recorder(Window(1, 1, "App", "", 0, 0, 200, 100), tmp_path, region=True)
    session.capture = Mock(return_value=False)
    session.run(lambda message: None)
    assert session.capture.call_count == 1
    assert session.capture.call_args.args[:3] == ("screen", 12, 22)


def test_mac_native_capture_restores_mss_flags(monkeypatch):
    import sys

    import mss
    import pytest

    options = SimpleNamespace(IMAGE_OPTIONS=19)
    quartz = SimpleNamespace(kCGWindowImageNominalResolution=16, kCGWindowImageBestResolution=8)
    monkeypatch.setitem(sys.modules, "Quartz", quartz)
    monkeypatch.setattr(mss, "darwin", options, raising=False)
    monkeypatch.setattr(screen_backend, "sys", SimpleNamespace(platform="darwin"))

    def grab(bounds):
        assert options.IMAGE_OPTIONS == 11
        raise OSError("capture failed")

    with pytest.raises(OSError, match="capture failed"):
        screen_backend._grab(SimpleNamespace(grab=grab), {})
    assert options.IMAGE_OPTIONS == 19


def test_ignore_recording_controls_in_same_window(tmp_path, monkeypatch):
    target = Window(3, 1, "Browser", "Documentation", 0, 0, 100, 80)
    controls = replace(target, title="ClickDoc · test-key · 录制中")
    monkeypatch.setattr(recorder, "active_window", lambda *args: controls)
    session = recorder.Recorder(target, tmp_path, exclude_title="test-key")
    screen = Mock()
    session.sample(screen)
    assert not session.capture(screen, 30, 40, 1)
    screen.grab.assert_not_called()


def test_system_png_loses_metadata_before_checkpoint():
    import io

    buf = io.BytesIO()
    exif = Image.Exif()
    exif[315] = "Example Author"
    Image.new("RGB", (30, 20), "blue").save(buf, "PNG", exif=exif, icc_profile=b"profile")
    frame = screen_backend._decode_png(buf.getvalue())
    assert frame.info == {}
    assert frame.getpixel((5, 5)) == (0, 0, 255)
