"""Optional global controls. Only action names enter the recorder queue."""

import sys
from functools import partial

DEFAULTS = {
    "pause": "ctrl+alt+p",
    "stop": "ctrl+alt+s",
    "undo": "ctrl+alt+z",
    "capture": "ctrl+alt+c",
}


def parse_hotkeys(overrides: list[str]) -> dict[str, str]:
    bindings = DEFAULTS.copy()
    for option in overrides:
        action, _, value = option.lower().partition("=")
        *mods, letter = value.split("+")
        if (
            action not in bindings
            or not mods
            or len(set(mods)) != len(mods)
            or not set(mods) <= {"ctrl", "alt", "shift", "cmd"}
            or not letter.isascii()
            or not letter.isalpha()
            or len(letter) != 1
        ):
            raise ValueError(f"快捷键格式错误：{option}，例如 stop=ctrl+shift+s")
        bindings[action] = "+".join([*sorted(mods), letter])
    combos = [frozenset(keys.split("+")) for keys in bindings.values()]
    if any(a <= b for i, a in enumerate(combos) for j, b in enumerate(combos) if i != j):
        raise ValueError("快捷键重复或互相包含，请换用其他组合")
    return bindings


def listener(bindings: dict[str, str], send):
    from pynput import keyboard

    mapping = {}
    for action, value in bindings.items():
        *mods, letter = value.split("+")
        combo = "+".join([*(f"<{mod}>" for mod in mods), letter])
        mapping[combo] = partial(send, action)
    if sys.platform != "darwin":
        return keyboard.GlobalHotKeys(mapping)

    from pynput._util.darwin_vks import SYMBOLS

    class MacShortcuts(keyboard.GlobalHotKeys):
        def canonical(self, key):
            # Option may produce π, ß, Ω or ç instead of the letter on the key.
            if isinstance(key, keyboard.KeyCode) and key.vk in SYMBOLS:
                return keyboard.KeyCode.from_char(SYMBOLS[key.vk].lower())
            return super().canonical(key)

    return MacShortcuts(mapping)
