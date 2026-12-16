"""Non-destructive edits in original PNG pixels. Rectangles exclude right/bottom."""

import math
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .annotator import COLORS, LIGHT, RED, annotate_click

Box = tuple[int, int, int, int]
MASK = "#171c1b"
STROKES = (2, 3, 4, 6, 9)
MARK_KINDS = ("mask", "rect", "ellipse", "arrow", "text", "brush")


@dataclass(frozen=True)
class Mark:
    kind: str
    points: tuple[int, ...]
    text: str = ""
    size: int = 100  # Text size or brush width, in percent.
    color: str = RED
    stroke: int = 3


@dataclass(frozen=True)
class Edits:
    crop: Box | None = None
    marks: tuple[Mark, ...] = ()
    ring: int = 100  # Percentage of the default radius. Zero hides the ring and badge.
    ring_color: str = RED


def parse_edits(data: dict, size: tuple[int, int]) -> Edits:
    """Validate the entire recipe. Never silently drop a malformed redaction."""
    width, height = size

    def coordinates(value, *, point=False, arrow=False, brush=False):
        if brush:
            if not isinstance(value, list) or not 2 <= len(value) <= 16384 or len(value) % 2:
                raise ValueError("画笔轨迹无效")
            count = len(value)
        else:
            count = 2 if point else 4
        if not isinstance(value, list) or len(value) != count:
            raise ValueError("无效坐标")
        for index, v in enumerate(value):
            limit = (width, height)[index % 2]
            # Only a rectangle's exclusive end may reach the image dimensions.
            if index >= 2 and not (arrow or brush):
                limit += 1
            if type(v) is not int or not 0 <= v < limit:
                raise ValueError("坐标超出原图")
        if not (point or arrow or brush) and (value[2] <= value[0] or value[3] <= value[1]):
            raise ValueError("框选范围为空")
        return tuple(value)

    if not isinstance(data, dict):
        raise TypeError("无效编辑内容")
    crop = coordinates(data["crop"]) if data.get("crop") is not None else None
    items = data.get("marks", [])
    if not isinstance(items, list) or len(items) > 100:
        raise ValueError("每步最多 100 个标注")
    marks = []
    for item in items:
        kind = item.get("kind") if isinstance(item, dict) else None
        if kind not in MARK_KINDS:
            raise ValueError("不支持的标注")
        points = coordinates(
            item.get("points"),
            point=kind == "text",
            arrow=kind == "arrow",
            brush=kind == "brush",
        )
        text = item.get("text", "")
        if (
            not isinstance(text, str)
            or len(text) > 120
            or (kind == "text" and not text.strip())
        ):
            raise ValueError("无效的标注文字")
        text.encode("utf-8")
        size = item.get("size", 100)
        if type(size) is not int or not 50 <= size <= 400:
            raise ValueError("标注大小无效")
        color = item.get("color", RED)
        stroke = item.get("stroke", 4 if kind == "brush" else 3)
        if color not in COLORS or type(stroke) is not int or stroke not in STROKES:
            raise ValueError("标注颜色或线宽无效")
        marks.append(Mark(kind, points, text, size, color, stroke))
    ring = data.get("ring", 100)
    if type(ring) is not int or (ring != 0 and not 50 <= ring <= 300):
        raise ValueError("无效的红圈大小")
    ring_color = data.get("ringColor", RED)
    if ring_color not in COLORS:
        raise ValueError("点击圈颜色无效")
    return Edits(crop, tuple(marks), ring, ring_color)


@lru_cache(maxsize=10)
def _label_font(size):
    for name in (
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "msyh.ttc",
        "NotoSansCJK-Regular.ttc",
        "wqy-zenhei.ttc",
        "DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _paint(
    image: Image.Image,
    marks: tuple[Mark, ...],
    scale: float,
    label_boxes: dict[int, Box] | None,
):
    draw = ImageDraw.Draw(image)
    for i, mark in enumerate(marks):
        stroke = max(2, round(mark.stroke * scale))
        if mark.kind == "text":
            font = _label_font(max(6, round(max(12, 18 * scale) * mark.size / 100)))
            pad = max(1, round(6 * scale * mark.size / 100))
            box = draw.multiline_textbbox((0, 0), mark.text, font)
            w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
            x, y = mark.points
            left = max(0, min(x, image.width - w))
            top = max(0, min(y, image.height - h))
            rect = (left, top, left + w, top + h)
            if label_boxes is not None:
                # Report the final bounds after clamping to image edges.
                label_boxes[i] = rect
            # Leave the screenshot visible between and around the glyphs.
            draw.multiline_text(
                (left + pad - box[0], top + pad - box[1]),
                mark.text,
                fill=mark.color,
                font=font,
                stroke_width=max(1, round(scale * mark.size / 100)),
                stroke_fill=MASK if mark.color in LIGHT else "white",
            )
        elif mark.kind in ("rect", "ellipse"):
            x, y, u, v = mark.points
            outline = draw.rectangle if mark.kind == "rect" else draw.ellipse
            outline((x, y, u - 1, v - 1), outline=mark.color, width=stroke)
        elif mark.kind == "brush":
            path = mark.points
            width = max(2, round(mark.stroke * scale * mark.size / 100))
            if len(path) > 2:
                draw.line(path, fill=mark.color, width=width, joint="curve")
            radius = (width - 1) / 2
            for x, y in (path[:2], path[-2:]):
                draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=mark.color)
        elif mark.kind == "arrow":
            x, y, u, v = mark.points
            length = math.hypot(u - x, v - y)
            if length == 0:
                continue
            dx, dy = (u - x) / length, (v - y) / length
            head = min(length * 0.65, (10 + 2 * mark.stroke) * scale)
            a, b = u - head * dx, v - head * dy
            r = head * 0.48
            draw.line((x, y, a + dx, b + dy), fill=mark.color, width=stroke)
            draw.polygon(
                [(u, v), (a - r * dy, b + r * dx), (a + r * dy, b - r * dx)], fill=mark.color
            )
    # Paint solid masks over all user annotations before deriving either output.
    for mark in marks:
        if mark.kind == "mask":
            image.paste(MASK, mark.points)


def render(
    source: Image.Image,
    edits: Edits,
    x: float,
    y: float,
    scale: float,
    number: int | None,
    focus: bool,
    label_boxes: dict[int, Box] | None = None,
) -> Image.Image:
    image = source.convert("RGB")
    image.info.clear()
    if edits.marks:
        _paint(image, edits.marks, scale, label_boxes)
    if edits.crop:
        left, top, _, _ = edits.crop
        image = image.crop(edits.crop)
        x, y = x - left, y - top
    if focus:
        width = min(image.width, round(480 * scale))
        height = min(image.height, round(270 * scale))
        left = max(0, min(round(x - width / 2), image.width - width))
        top = max(0, min(round(y - height / 2), image.height - height))
        image = image.crop((left, top, left + width, top + height))
        x, y = x - left, y - top
    if number is None or not edits.ring:
        return image
    return annotate_click(
        image,
        x,
        y,
        step_num=number,
        scale=scale,
        ring_percent=edits.ring,
        color=edits.ring_color,
    )
