import sys
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from clickdoc import hotkeys, recorder


@pytest.mark.parametrize(
    "override",
    [
        "stop=s",
        "go=ctrl+y",
        "undo=ctrl+ctrl+z",
        "stop=alt+ctrl+p",
        "pause=alt+c",
        "pause=fn+alt+y",
    ],
)
def test_invalid_bindings(override):
    with pytest.raises(ValueError):
        hotkeys.parse_hotkeys([override])


def test_actions_and_pause(monkeypatch, tmp_path):
    target = recorder.Window(1, 1, "demo", "", 0, 0, 400, 300)
    controls = hotkeys.parse_hotkeys(["stop=CTRL+shift+Q"])
    r = recorder.Recorder(target, tmp_path, bindings=controls)
    mouse = SimpleNamespace(
        Listener=lambda **kw: nullcontext(SimpleNamespace(is_alive=lambda: True)),
        Controller=lambda: SimpleNamespace(position=(80, 90)),
    )

    def register(actions):
        for combo in [
            "<ctrl>+<alt>+p",
            "<ctrl>+<alt>+c",
            "<ctrl>+<alt>+p",
            "<ctrl>+<alt>+c",
            "<ctrl>+<alt>+z",
            "<ctrl>+<shift>+q",
        ]:
            actions[combo]()
        return nullcontext(SimpleNamespace(is_alive=lambda: True))

    monkeypatch.setattr(hotkeys, "sys", SimpleNamespace(platform="linux"))
    keyboard = SimpleNamespace(GlobalHotKeys=register)
    monkeypatch.setitem(sys.modules, "pynput", SimpleNamespace(mouse=mouse, keyboard=keyboard))
    monkeypatch.setattr(recorder, "_pause_requested", lambda: False)
    monkeypatch.setattr(recorder, "open_screen", lambda region: nullcontext(None))
    r.capture = Mock()
    r.undo = Mock()
    r.run(lambda msg: None)
    r.capture.assert_called_once()
    assert r.capture.call_args.args[:3] == (None, 80, 90)
    assert r.capture.call_args.kwargs == {"manual": True}
    r.undo.assert_called_once()
    assert not r.paused


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS Option key translation")
def test_option_key_translation():
    from pynput import keyboard

    events = []
    handler = hotkeys.listener(hotkeys.parse_hotkeys([]), events.append)
    for vk, symbol in [(35, "π"), (1, "ß"), (6, "Ω"), (8, "ç")]:
        keys = [keyboard.Key.ctrl, keyboard.Key.alt, keyboard.KeyCode.from_char(symbol, vk=vk)]
        for key in keys:
            handler.on_press(key, False)
        for key in reversed(keys):
            handler.on_release(key, False)
    assert events == ["pause", "stop", "undo", "capture"]
