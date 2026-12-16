"""Local desktop preferences. Project data never becomes part of a setting."""

import json
import re
from copy import deepcopy

from .annotator import COLORS, RED
from .editing import STROKES
from .publication import Publication
from .recovery import atomic_json

KEY_LABELS = {"record": "开始或结束", "pause": "暂停或继续", "undo": "撤销上一步"}
MODIFIERS = ("⌃⌥", "⌃⇧", "⌥⇧", "⌃⌥⇧", "⌥⌘", "⌃⌘")
DEFAULTS = {
    "countdown": 5,
    "quick": 3,
    "debounce": 0.8,
    "floating": True,
    "autoTitle": False,
    "ring": 100,
    "color": RED,
    "stroke": 3,
    "formats": ["markdown", "html"],
    "quality": 100,
    "template": "minimal",
    "enabled": True,
    "keys": {"record": "⌃⌥R", "pause": "⌃⌥P", "undo": "⌃⌥Z"},
}


def validate(data):
    if not isinstance(data, dict) or data.keys() != DEFAULTS.keys():
        raise ValueError("设置不完整")
    for key, choices in (
        ("countdown", (3, 5, 8, 10)),
        ("quick", (3, 5, 8, 10)),
        ("debounce", (0, 0.3, 0.5, 0.8, 1, 1.5, 2)),
        ("ring", (50, 75, 100, 125, 150, 200)),
        ("color", COLORS),
        ("stroke", STROKES),
        ("quality", (75, 85, 95, 100)),
        ("template", ("minimal", "professional", "dark")),
    ):
        if (
            type(data[key]) is bool
            or data[key] not in choices
            or (type(DEFAULTS[key]) is int and type(data[key]) is not int)
        ):
            raise ValueError(f"无效的设置项 {key}")
    if any(type(data[k]) is not bool for k in ("floating", "autoTitle", "enabled")):
        raise ValueError("开关设置无效")
    keys = data["keys"]
    if not isinstance(keys, dict) or keys.keys() != KEY_LABELS.keys():
        raise ValueError("快捷键设置不完整")
    seen = {}
    for action, value in keys.items():
        if (
            not isinstance(value, str)
            or value[:-1] not in MODIFIERS
            or not re.fullmatch("[A-Z]", value[-1:])
        ):
            raise ValueError("快捷键需要组合键和一个字母")
        if value in seen:
            raise ValueError(f"「{seen[value]}」与「{KEY_LABELS[action]}」快捷键重复")
        seen[value] = KEY_LABELS[action]
    Publication.parse(publication(data))
    return data


def publication(prefs):
    return {k: prefs[k] for k in ("formats", "quality", "template")}


class Preferences:
    def __init__(self, root):
        self.path = root / "preferences.json"
        self.values = deepcopy(DEFAULTS)
        if self.path.is_file() and not self.path.is_symlink():
            try:
                self.values = validate(json.loads(self.path.read_text(encoding="utf-8")))
            except (ValueError, TypeError, RecursionError, OSError):
                pass

    def save(self, data):
        validate(data)
        atomic_json(self.path, data)
        self.values = data
