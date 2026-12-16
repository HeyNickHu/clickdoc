"""Read one window surface on macOS, or the visible desktop region using MSS."""

import io
import subprocess
import sys
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from .window import Window


def _mac_snapshot(window: Window) -> Callable[[], Image.Image] | None:
    import objc
    import Quartz as q

    with objc.autorelease_pool():
        # CGRectNull captures the complete backing surface, including off-display content.
        ref = q.CGWindowListCreateImage(
            q.CGRectNull,
            q.kCGWindowListOptionIncludingWindow,
            window.id,
            q.kCGWindowImageBoundsIgnoreFraming | q.kCGWindowImageBestResolution,
        )
        if ref is None:
            return None
        if not q.CGImageGetWidth(ref) or not q.CGImageGetHeight(ref):
            return None
        # Keep the immutable CGImage in the buffer. Convert only the accepted frame.
        return partial(_decode_mac, ref)


def _decode_mac(ref) -> Image.Image:
    import objc
    import Quartz as q

    with objc.autorelease_pool():
        width, height = q.CGImageGetWidth(ref), q.CGImageGetHeight(ref)
        # Normalize wide-gamut and transparent surfaces before encoding PNGs.
        ctx = q.CGBitmapContextCreate(
            None,
            width,
            height,
            8,
            width * 4,
            q.CGColorSpaceCreateWithName(q.kCGColorSpaceSRGB),
            q.kCGImageAlphaNoneSkipLast,
        )
        if ctx is None:
            raise RuntimeError("无法创建截图，请尝试缩小目标窗口。")
        rect = ((0, 0), (width, height))
        q.CGContextSetRGBFillColor(ctx, 1, 1, 1, 1)
        q.CGContextFillRect(ctx, rect)
        q.CGContextDrawImage(ctx, rect, ref)
        data = q.CGBitmapContextGetData(ctx).as_buffer(width * height * 4)
        return Image.frombytes("RGB", (width, height), data, "raw", "RGBX")


def clip_window(window: Window, desktop: dict) -> Window | None:
    left = max(window.left, desktop["left"])
    top = max(window.top, desktop["top"])
    right = min(window.left + window.width, desktop["left"] + desktop["width"])
    bottom = min(window.top + window.height, desktop["top"] + desktop["height"])
    if right <= left or bottom <= top:
        return None
    return replace(window, left=left, top=top, width=right - left, height=bottom - top)


@dataclass
class MacDesktop:
    """Use MSS display geometry with the macOS screenshot utility."""

    monitors: list[dict]


@contextmanager
def open_screen(region: bool):
    if sys.platform == "darwin" and not region:
        yield None
        return

    from mss import MSS

    with MSS() as screen:
        yield MacDesktop(screen.monitors) if sys.platform == "darwin" else screen


def _grab(screen, bounds):
    if sys.platform != "darwin":
        return screen.grab(bounds)

    import Quartz
    from mss import darwin

    previous = darwin.IMAGE_OPTIONS
    try:
        darwin.IMAGE_OPTIONS = (
            previous & ~Quartz.kCGWindowImageNominalResolution
        ) | Quartz.kCGWindowImageBestResolution
        return screen.grab(bounds)
    finally:
        darwin.IMAGE_OPTIONS = previous


def read_window(screen, window: Window) -> tuple[Window, Callable[[], Image.Image]] | None:
    if screen is None:
        decode = _mac_snapshot(window)
        return (window, decode) if decode else None

    visible = clip_window(window, screen.monitors[0])
    if not visible:
        return None
    if isinstance(screen, MacDesktop):
        # The legacy full-display Quartz bridge may stall for 30s on recent
        # macOS. The local system utility respects NSWindowSharingNone and
        # returns backing pixels. Only the encoded bytes outlive this scope.
        rect = ",".join(str(visible.bounds[k]) for k in ("left", "top", "width", "height"))
        with TemporaryDirectory(prefix=".clickdoc-frame-") as directory:
            path = Path(directory) / "frame.png"
            try:
                subprocess.run(
                    ["/usr/sbin/screencapture", "-x", "-t", "png", "-R" + rect, str(path)],
                    capture_output=True,
                    check=True,
                    timeout=5,
                )
            except subprocess.SubprocessError as exc:
                raise RuntimeError("无法截取所选区域，请检查屏幕录制权限") from exc
            if not path.is_file():
                return None
            data = path.read_bytes()
        return visible, partial(_decode_png, data)
    shot = _grab(screen, visible.bounds)
    return visible, lambda: Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def _decode_png(data):
    with Image.open(io.BytesIO(data)) as source:
        image = source.convert("RGB")
        # A system PNG can include a profile or EXIF. Persist only captured pixels.
        image.info.clear()
        return image
