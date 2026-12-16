"""Render the marker on a small supersampled patch, even for large source images."""

from functools import lru_cache
from math import ceil

from PIL import Image, ImageDraw, ImageFont

RED = "#ed2436"
COLORS = (RED, "#2563eb", "#09854f", "#ffce19", "#171c1b", "#ffffff")
LIGHT = ("#ffce19", "#ffffff")
SS = 3


@lru_cache(maxsize=12)
def _font(size: int):
    for path in (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "arialbd.ttf",
        "DejaVuSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def annotate_click(
    image: Image.Image,
    rel_x: float,
    rel_y: float,
    step_num: int,
    *,
    scale: float = 1.0,
    ring_percent: int = 100,
    color: str = RED,
) -> Image.Image:
    """Return a marked copy. Coordinates are screenshot pixels, scale is pixels per point."""
    if not 50 <= ring_percent <= 300:
        raise ValueError("ring_percent must be between 50 and 300")
    if step_num < 1 or scale <= 0:
        raise ValueError("step_num and scale must be positive")
    text = str(step_num)
    r = round(20 * scale * ring_percent / 100)
    badge = ceil((14 + max(0, len(text) - 2) * 4) * scale)
    x, y = round(rel_x), round(rel_y)

    # Flip the badge inwards at edges so the number stays readable.
    offset = round((r + badge) * 0.70)

    def position(center: int, size: int, direction: int) -> int:
        margin = badge + ceil(3 * scale)
        candidate = center + direction * offset
        if not margin <= candidate <= size - margin:
            candidate = center - direction * offset
        return max(margin, min(size - margin, candidate)) if size >= margin * 2 else size // 2

    bx, by = position(x, image.width, 1), position(y, image.height, -1)
    pad = ceil(4 * scale) + 3
    left, top = min(x - r, bx - badge) - pad, min(y - r, by - badge) - pad
    width = max(x + r, bx + badge) + pad - left
    height = max(y + r, by + badge) + pad - top
    patch = Image.new("RGBA", (width * SS, height * SS))
    draw = ImageDraw.Draw(patch)

    def circle(cx, cy, radius, **style):
        cx, cy = (cx - left) * SS, (cy - top) * SS
        radius *= SS
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), **style)

    unit = SS * scale
    contrast = "#171c1b" if color in LIGHT else "white"
    circle(x, y, r + scale, outline=contrast, width=round(5 * unit))
    circle(x, y, r, outline=color, width=round(3 * unit))
    circle(bx, by, badge, fill=color, outline=contrast, width=round(2 * unit))
    font = _font(round(16 * unit))
    l, t, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text(
        ((bx - left) * SS - (l + right) / 2, (by - top) * SS - (t + bottom) / 2),
        text,
        contrast,
        font,
    )
    patch = patch.resize((width, height), Image.Resampling.LANCZOS)
    output = image.copy()
    output.paste(patch, (left, top), patch)
    return output
