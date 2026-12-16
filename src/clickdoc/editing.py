"""Non-destructive edits in original PNG pixels. Rectangles exclude right/bottom."""

import math
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .annotator import COLORS, LIGHT, RED, annotate_click

Box = tuple[int, int, int, int]
MASK = "#171c1b"
STROKES = (2, 3, 4, 6, 9)
MARK_KINDS = ("mask", "rect", "ellipse", "arrow", "text", "brush", "lens")


@dataclass(frozen=True)
class Mark:
    kind: str
    points: tuple[int, ...]
    text: str = ""
    size: int = 100  # Text size or brush width, in percent.
    color: str = RED
    stroke: int = 3
    hidden: bool = False
    locked: bool = False
    source: Box | None = None


@dataclass(frozen=True)
class Edits:
    crop: Box | None = None
    marks: tuple[Mark, ...] = ()
    ring: int = 100  # Percentage of the default radius. Zero hides the ring and badge.
    ring_color: str = RED
    ring_hidden: bool = False
    ring_locked: bool = False
    # Older recipes put all masks above other marks, then the ring.
    ring_index: int | None = None


def _flag(item, key):
    value = item.get(key, False)
    if type(value) is not bool:
        raise ValueError("无效的图层状态")
    return value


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
        marks.append(
            Mark(
                kind,
                points,
                text,
                size,
                color,
                stroke,
                _flag(item, "hidden"),
                _flag(item, "locked"),
                coordinates(item.get("source")) if kind == "lens" else None,
            )
        )
    ring = data.get("ring", 100)
    if type(ring) is not int or (ring != 0 and not 50 <= ring <= 300):
        raise ValueError("无效的红圈大小")
    ring_color = data.get("ringColor", RED)
    if ring_color not in COLORS:
        raise ValueError("点击圈颜色无效")
    index = data.get("ringIndex")
    if index is not None and (type(index) is not int or not 0 <= index <= len(marks)):
        raise ValueError("无效的图层顺序")
    return Edits(
        crop,
        tuple(marks),
        ring,
        ring_color,
        _flag(data, "ringHidden"),
        _flag(data, "ringLocked"),
        index,
    )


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
    order: list[int],
    lens_base: Image.Image | None,
):
    draw = ImageDraw.Draw(image)
    for i in order:
        mark = marks[i]
        # Mask visibility is an editor-only preference. Never reveal original pixels.
        if mark.kind == "mask":
            image.paste(MASK, mark.points)
            continue
        if mark.hidden:
            continue
        stroke = max(2, round(mark.stroke * scale))
        if mark.kind == "lens":
            a, b, c, d = mark.source
            x, y, u, v = mark.points
            ratio = min((u - x) / (c - a), (v - y) / (d - b))
            w, h = max(1, round((c - a) * ratio)), max(1, round((d - b) * ratio))
            left, top = x + (u - x - w) // 2, y + (v - y - h) // 2
            # Start the leader at the frame, leaving the original detail readable.
            cx, cy = (a + c) / 2, (b + d) / 2
            dx, dy = (x + u) / 2 - cx, (y + v) / 2 - cy
            fraction = 1 / max(1, abs(2 * dx / (c - a)), abs(2 * dy / (d - b)))
            draw.line(
                (cx + dx * fraction, cy + dy * fraction, cx + dx, cy + dy),
                fill=mark.color,
                width=stroke,
            )
            draw.rectangle((a, b, c - 1, d - 1), outline=mark.color, width=stroke)
            tile = lens_base.crop(mark.source).resize((w, h), Image.Resampling.LANCZOS)
            image.paste(tile, (left, top))
            draw.rectangle(
                (left, top, left + w - 1, top + h - 1), outline=mark.color, width=stroke
            )
        elif mark.kind == "text":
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


def viewport_size(size, crop, scale, focus):
    if crop:
        left, top, right, bottom = crop
        size = right - left, bottom - top
    if focus:
        return min(size[0], round(480 * scale)), min(size[1], round(270 * scale))
    return size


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
    left, top, right, bottom = edits.crop or (0, 0, image.width, image.height)
    lens_base = None
    if any(m.kind == "lens" and not m.hidden for m in edits.marks):
        # Never magnify pixels outside the user's crop or behind a mask,
        # including hidden masks and masks higher in the layer stack.
        lens_base = Image.new("RGB", image.size, MASK)
        lens_base.paste(image.crop((left, top, right, bottom)), (left, top))
        for mark in edits.marks:
            if mark.kind == "mask":
                lens_base.paste(MASK, mark.points)
    if focus:
        width, height = viewport_size(image.size, edits.crop, scale, focus)
        left = min(max(left, left + round(x - left - width / 2)), right - width)
        top = min(max(top, top + round(y - top - height / 2)), bottom - height)
        right, bottom = left + width, top + height
    area = left, top, right, bottom
    full = area == (0, 0, *image.size)
    order = list(range(len(edits.marks)))
    split = edits.ring_index
    if split is None:
        order.sort(key=lambda i: edits.marks[i].kind == "mask")
        split = len(order)
    if split:
        _paint(image, edits.marks, scale, label_boxes, order[:split], lens_base)
    if number is not None and edits.ring and not edits.ring_hidden:
        ring = annotate_click(
            image if full else image.crop(area),
            x - left,
            y - top,
            step_num=number,
            scale=scale,
            ring_percent=edits.ring,
            color=edits.ring_color,
        )
        if split == len(order):
            return ring
        if full:
            image = ring
        else:
            image.paste(ring, area)
        del ring
    # Draw in original coordinates even for a cropped or focused viewport.
    if split < len(order):
        _paint(image, edits.marks, scale, label_boxes, order[split:], lens_base)
    return image if full else image.crop(area)
