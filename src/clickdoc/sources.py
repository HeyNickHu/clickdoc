"""One-shot source previews. Keep only short-lived window handles after responding."""

import io
import secrets
import threading
from dataclasses import replace
from time import monotonic

from PIL import Image

from .screen import open_screen, read_window
from .window import Window, prepare_desktop, visible_windows


def screens(screen):
    return [
        Window(-i, 0, f"显示器 {i}", "", m["left"], m["top"], m["width"], m["height"])
        for i, m in enumerate(screen.monitors[1:], 1)
    ]


def region(display, box):
    if not (isinstance(box, list) and len(box) == 4 and all(type(n) is int for n in box)):
        raise ValueError("请框选录制区域")
    x, y, r, b = box
    if not (
        0 <= x < r <= display.width and 0 <= y < b <= display.height and min(r - x, b - y) >= 32
    ):
        raise ValueError("区域须在屏幕内且不小于 32 × 32")
    return replace(
        display,
        left=display.left + x,
        top=display.top + y,
        width=r - x,
        height=b - y,
        app="自定义区域",
    )


class SourcePicker:
    def __init__(self):
        self.choices = {}
        self.lock = threading.Lock()

    def preview(self, mode):
        """Return lightweight choices first, before taking any screenshots."""
        if mode not in ("window", "screen", "region"):
            raise ValueError("请选择窗口、屏幕或区域")
        try:
            prepare_desktop()
            if mode == "window":
                targets = list(visible_windows())
            else:
                with open_screen(True) as screen:
                    targets = screens(screen)
        except Exception as exc:
            raise ValueError(str(exc) or "无法读取录制来源，请检查系统权限") from exc

        now = monotonic()
        result = []
        with self.lock:
            self.choices = {k: v for k, v in self.choices.items() if v[0] > now}
            for target in targets[:36]:
                key = secrets.token_hex(16)
                self.choices[key] = (now + 180, mode, target)
                result.append(
                    {
                        "key": key,
                        "label": str(target.title or target.app),
                        "app": str(target.app),
                        "width": int(target.width),
                        "height": int(target.height),
                        "image": "thumbnail." + key,
                    }
                )
            while len(self.choices) > 144:
                self.choices.pop(next(iter(self.choices)))
        return result

    def _choice(self, key):
        with self.lock:
            choice = self.choices.get(key)
        if not choice or choice[0] < monotonic():
            raise ValueError("录制来源已过期，请刷新后重新选择")
        return choice[1:]

    def thumbnail(self, key):
        mode, target = self._choice(key)
        try:
            with open_screen(mode != "window") as screen:
                frame = read_window(screen, target)
                if not frame:
                    raise ValueError("该窗口已关闭或不允许截图")
                with frame[1]() as image:
                    image.thumbnail(
                        (1280, 800) if mode == "region" else (360, 220),
                        Image.Resampling.BILINEAR,
                    )
                    stream = io.BytesIO()
                    image.save(stream, format="JPEG", quality=78)
                    return stream.getvalue()
        except Exception as exc:
            raise ValueError("无法获取缩略图，请刷新或检查屏幕录制权限") from exc

    def resolve(self, data):
        key = data.get("source")
        if key is None:
            return None
        mode, target = self._choice(key)
        return region(target, data.get("box")) if mode == "region" else target
