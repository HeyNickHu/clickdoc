"""Collect native events without blocking the OS hooks on image processing."""

import select
import sys
from collections import deque
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from queue import Empty, Queue
from time import monotonic

from PIL import Image, ImageChops, ImageStat

from . import hotkeys
from .annotator import annotate_click
from .screen import open_screen, read_window
from .window import Window, active_window

SAMPLE_INTERVAL = 0.16
FRAME_TTL = 0.45


class View(str, Enum):
    FULL = "full"
    FOCUS = "focus"
    BOTH = "both"


@dataclass(frozen=True)
class Capture:
    raw: Path
    x: float
    y: float
    scale: float
    window_name: str

    def render(self, number: int, *, focus: bool = False) -> Image.Image:
        with Image.open(self.raw) as source:
            x, y = self.x, self.y
            if focus:
                # Keep original pixels. Shift the crop inward near edges, then draw
                # the marker using the new origin so its badge cannot be cut off.
                width = min(source.width, round(480 * self.scale))
                height = min(source.height, round(270 * self.scale))
                left = max(0, min(round(x - width / 2), source.width - width))
                top = max(0, min(round(y - height / 2), source.height - height))
                source = source.crop((left, top, left + width, top + height))
                x, y = x - left, y - top
            return annotate_click(source, x, y, step_num=number, scale=self.scale)


@dataclass
class Frame:
    window: Window
    area: Window
    decode: Callable[[], Image.Image]
    at: float


@dataclass
class Fingerprint:
    size: tuple[int, int]
    title: str
    point: tuple[float, float]
    scene: Image.Image
    patch: Image.Image

    @classmethod
    def make(cls, image, title, x, y, scale):
        r = round(48 * scale)
        px, py = round(x), round(y)
        patch = image.crop((px - r, py - r, px + r, py + r))
        return cls(
            image.size,
            title,
            (x / scale, y / scale),
            image.resize((192, 108), Image.Resampling.BOX),
            patch.resize((64, 64), Image.Resampling.BOX),
        )

    def similar(self, other: "Fingerprint") -> bool:
        if self.size != other.size or self.title != other.title:
            return False
        if max(abs(a - b) for a, b in zip(self.point, other.point)) > 6:
            return False
        # A small checkbox change may be invisible in a thumbnail of the whole screen.
        for a, b in ((self.scene, other.scene), (self.patch, other.patch)):
            diff = ImageStat.Stat(ImageChops.difference(a, b))
            if max(diff.mean) > 1.5 or max(diff.rms) > 7:
                return False
        return True


class Recorder:
    def __init__(
        self,
        target: Window,
        directory: Path,
        debounce: float = 0.8,
        *,
        pre_click: bool = True,
        dedup: bool = True,
        region: bool = False,
        bindings: dict[str, str] | None = None,
    ):
        self.target = target
        self.directory = directory
        self.debounce = debounce
        self.pre_click = pre_click
        self.dedup = dedup
        self.region = region
        self.bindings = bindings
        self.paused = False
        self.captures: list[Capture] = []
        self.last_click = float("-inf")
        self.frames: deque[Frame] = deque(maxlen=2)
        self.previous: Fingerprint | None = None
        self.status = ""

    def toggle_pause(self):
        self.paused = not self.paused
        self._reset()

    def _reset(self):
        self.frames.clear()
        self.previous = None
        self.last_click = float("-inf")

    def undo(self):
        if self.captures:
            self.captures[-1].raw.unlink(missing_ok=True)
            self.captures.pop()
        self._reset()

    def _read(self, screen, window, point=None) -> Frame | None:
        result = read_window(screen, window)
        at = monotonic()
        after = active_window(point)
        if not after or not window.matches(after) or window.bounds != after.bounds:
            self._reset()
            return None
        if result is None:
            self.frames.clear()
            return None
        area, decode = result
        return Frame(window, area, decode, at)

    def sample(self, screen):
        if self.paused or not self.pre_click:
            return
        current = active_window()
        if not current or not self.target.matches(current):
            self._reset()
            return
        if self.frames and current.bounds != self.frames[-1].window.bounds:
            self.frames.clear()
        frame = self._read(screen, current)
        if frame:
            self.frames.append(frame)

    def capture(self, screen, x: float, y: float, when: float, *, manual=False) -> bool:
        self.status = ""
        if self.paused or (not manual and when - self.last_click < self.debounce):
            self.frames.clear()
            return False
        window = active_window((x, y))
        if not window or not self.target.matches(window) or not window.contains(x, y):
            self.frames.clear()
            if manual:
                self.status = "请把指针移至已锁定的前台窗口内"
            return False
        frame = None
        if not manual:
            frame = next(
                (
                    f
                    for f in reversed(self.frames)
                    if 0 <= when - f.at <= FRAME_TTL
                    and f.at > self.last_click
                    and f.window.bounds == window.bounds
                    and f.window.matches(window)
                    and f.area.contains(x, y)
                ),
                None,
            )
        self.frames.clear()
        before = frame is not None
        if frame is None:
            frame = self._read(screen, window, (x, y))
        if not frame or not frame.area.contains(x, y):
            self.status = "此帧无法获取，已跳过。请检查窗口和屏幕录制权限。"
            return False
        image, area = frame.decode(), frame.area
        sx, sy = image.width / area.width, image.height / area.height
        px, py = (x - area.left) * sx, (y - area.top) * sy
        scale = min(sx, sy)
        title = area.title or area.app
        current = Fingerprint.make(image, title, px, py, scale) if self.dedup else None
        if (
            not manual
            and current
            and self.previous
            and when - self.last_click <= 3
            and current.similar(self.previous)
        ):
            self.status = "同位置画面未变化，跳过重复步骤"
            return False
        raw = self.directory / f"_raw_{len(self.captures) + 1:02d}.png"
        image.save(raw, compress_level=1)
        self.captures.append(Capture(raw, px, py, scale, title))
        self.previous = current
        self.last_click = when
        kind = "手动" if manual else "点击前" if before else "即时"
        self.status = (
            f"已记录第 {len(self.captures)} 步 · {kind} · {image.width} × {image.height} px"
        )
        return True

    def run(self, report: Callable[[str], None]) -> None:
        from pynput import mouse

        events: Queue[tuple[str, float, float, float]] = Queue()

        def send(action, x=0, y=0):
            events.put_nowait((action, x, y, monotonic()))

        def on_click(x, y, button, pressed):
            if (
                pressed
                and button == mouse.Button.left
                and not self.paused
                and events.qsize() < 32
            ):
                send("click", x, y)

        with ExitStack() as stack:
            screen = stack.enter_context(open_screen(self.region))
            listener = stack.enter_context(mouse.Listener(on_click=on_click))
            keys = None
            if self.bindings:
                keys = stack.enter_context(hotkeys.listener(self.bindings, send))
            next_sample = 0.0
            try:
                while listener.is_alive():
                    if keys and not keys.is_alive():
                        report("快捷键监听已停止，仍可用终端控制。")
                        keys = None
                    if _pause_requested():
                        send("pause")
                    now = monotonic()
                    sampling = self.pre_click and not self.paused
                    if sampling and now >= next_sample and events.empty():
                        self.sample(screen)
                        next_sample = monotonic() + SAMPLE_INTERVAL
                    wait = min(0.1, max(0, next_sample - monotonic())) if sampling else 0.1
                    try:
                        action, x, y, when = events.get(timeout=wait)
                    except Empty:
                        continue
                    if action == "stop":
                        return
                    if action == "pause":
                        self.toggle_pause()
                        report("已暂停" if self.paused else "已继续录制")
                    elif action == "undo":
                        self.undo()
                        report(f"剩余 {len(self.captures)} 步")
                    elif not self.paused:
                        if action == "capture":
                            x, y = mouse.Controller().position
                            self.capture(screen, x, y, when, manual=True)
                        elif monotonic() - when <= 0.5:
                            self.capture(screen, x, y, when)
                        else:
                            continue
                        if self.status:
                            report(self.status)
                        next_sample = 0
                listener.join()
                raise RuntimeError("鼠标监听已停止，请检查辅助功能和输入监控权限。")
            except KeyboardInterrupt:
                return
            finally:
                self.frames.clear()
                self.previous = None


def _pause_requested() -> bool:
    """Read the controlling terminal independently of optional global shortcuts."""
    if not sys.stdin.isatty():
        return False
    if sys.platform == "win32":
        import msvcrt

        return msvcrt.kbhit() and msvcrt.getwch().lower() == "p"
    ready, _, _ = select.select([sys.stdin], [], [], 0)
    return bool(ready) and sys.stdin.readline().strip().lower() == "p"
