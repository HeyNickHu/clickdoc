"""Keep the native mouse callback short and do all screen I/O on the main thread."""

import select
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from queue import Empty, Queue
from time import monotonic

from PIL import Image

from .annotator import annotate_click
from .window import Window, active_window


def _grab(screen, bounds):
    if sys.platform != "darwin":
        return screen.grab(bounds)

    import Quartz
    from mss import darwin

    # MSS defaults to nominal resolution (one pixel per point), even on Retina.
    # This setting is module-wide, so keep it scoped to the synchronous grab.
    previous = darwin.IMAGE_OPTIONS
    try:
        darwin.IMAGE_OPTIONS = (
            previous & ~Quartz.kCGWindowImageNominalResolution
        ) | Quartz.kCGWindowImageBestResolution
        return screen.grab(bounds)
    finally:
        darwin.IMAGE_OPTIONS = previous


@dataclass(frozen=True)
class Capture:
    raw: Path
    x: float
    y: float
    scale: float
    window_name: str

    def render(self, number: int) -> Image.Image:
        with Image.open(self.raw) as source:
            return annotate_click(source, self.x, self.y, step_num=number, scale=self.scale)


class Recorder:
    def __init__(self, target: Window, directory: Path, debounce: float = 0.8):
        self.target = target
        self.directory = directory
        self.debounce = debounce
        self.paused = False
        self.captures: list[Capture] = []
        self.last_click = float("-inf")

    def capture(self, screen, x: float, y: float, when: float) -> bool:
        if self.paused or when - self.last_click < self.debounce:
            return False
        window = active_window((x, y))
        if not window or not self.target.matches(window) or not window.contains(x, y):
            return False
        shot = _grab(screen, window.bounds)
        # Discard races with app switches, resizing and window movement.
        after = active_window((x, y))
        if not after or not window.matches(after) or window.bounds != after.bounds:
            return False
        image = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        sx, sy = image.width / window.width, image.height / window.height
        raw = self.directory / f"_raw_{len(self.captures) + 1:02d}.png"
        image.save(raw, compress_level=1)
        self.captures.append(
            Capture(
                raw,
                (x - window.left) * sx,
                (y - window.top) * sy,
                min(sx, sy),
                window.title or window.app,
            )
        )
        self.last_click = when
        return True

    def run(self, report: Callable[[str], None]) -> None:
        from mss import MSS
        from pynput import mouse

        events: Queue[tuple[float, float, float]] = Queue(maxsize=32)

        def on_click(x, y, button, pressed):
            if (
                pressed
                and button == mouse.Button.left
                and not self.paused
                and not events.full()
            ):
                events.put_nowait((x, y, monotonic()))

        with MSS() as screen, mouse.Listener(on_click=on_click) as listener:
            try:
                while listener.is_alive():
                    if _pause_requested():
                        self.paused = not self.paused
                        report("已暂停，输入 p 回车继续" if self.paused else "已继续录制")
                    try:
                        x, y, when = events.get(timeout=0.1)
                    except Empty:
                        continue
                    # Never replay old clicks against a new foreground window.
                    if monotonic() - when <= 0.5 and self.capture(screen, x, y, when):
                        with Image.open(self.captures[-1].raw) as image:
                            report(
                                f"已记录第 {len(self.captures)} 步 · {image.width} × {image.height} px"
                            )
                listener.join()
                raise RuntimeError("鼠标监听已停止，请检查辅助功能和输入监控权限。")
            except KeyboardInterrupt:
                return


def _pause_requested() -> bool:
    """Read only the controlling terminal. No system-wide keyboard listener."""
    if not sys.stdin.isatty():
        return False
    if sys.platform == "win32":
        import msvcrt

        return msvcrt.kbhit() and msvcrt.getwch().lower() == "p"
    ready, _, _ = select.select([sys.stdin], [], [], 0)
    return bool(ready) and sys.stdin.readline().strip().lower() == "p"
