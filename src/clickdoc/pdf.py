"""Local A4 typesetting. Share pagination between lazy previews and full quality exports."""

import io
import os
import threading
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.pdfgen.canvas import Canvas

from .editing import viewport_size
from .publication import NOTICES
from .recorder import Capture, View

_WIDTH, _HEIGHT = A4
_MARGIN = 45
_CONTENT = _WIDTH - 2 * _MARGIN
_LOCK = threading.Lock()


@lru_cache(maxsize=1)
def _font():
    for path in (
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msyh.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/arphic/uming.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    ):
        if Path(path).is_file():
            try:
                font = TTFont("ClickdocSans", str(path))
                pdfmetrics.registerFont(font)
                return font.fontName
            except (OSError, TTFError):
                continue
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light"


def _lines(text, size, limit=_CONTENT):
    """Wrap CJK as well as uninterrupted URLs without losing explicit newlines."""
    font = _font()
    for line in text.expandtabs(4).splitlines():
        start = 0
        width = 0
        for i, ch in enumerate(line):
            w = pdfmetrics.stringWidth(ch, font, size)
            if width + w > limit and i > start:
                yield line[start:i]
                start = i
                width = 0
            width += w
        yield line[start:]


@dataclass(frozen=True)
class Picture:
    file: str
    size: tuple[int, int]
    capture: Capture | None = None
    number: int = 0
    focus: bool = False
    branding: bytes = b""

    def fit(self, width, height):
        w, h = self.size
        ratio = min(width / w, height / h, 1)
        return w * ratio, h * ratio

    def raster(self, settings, preview_size=None):
        if self.capture is None:
            return ImageReader(io.BytesIO(self.branding))
        # Apply all edits, including masks, at source resolution. The proof only
        # needs the pixels that can be displayed on the 2x paper surface.
        im = self.capture.render(self.number, focus=self.focus)
        if preview_size is None:
            if settings.quality < 100:
                return ImageReader(io.BytesIO(settings.encode(im)))
            if self.size != im.size:
                im = im.resize(self.size, Image.Resampling.LANCZOS)
            return ImageReader(im)
        w, h = preview_size
        im.thumbnail(
            (min(self.size[0], round(w * 2) + 1), min(self.size[1], round(h * 2) + 1)),
            Image.Resampling.LANCZOS,
        )
        out = io.BytesIO()
        if settings.quality == 100:
            # Avoid JPEG halos around small labels and redaction edges.
            return ImageReader(im)
        im.save(out, "JPEG", quality=settings.quality, subsampling=0)
        out.seek(0)
        return ImageReader(out)


@dataclass
class Page:
    rectangles: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    pictures: list = field(default_factory=list)
    bookmarks: list = field(default_factory=list)

    def draw(self, pdf, settings, directory=None):
        for color, box in self.rectangles:
            pdf.setFillColor(color)
            pdf.rect(*box, stroke=0, fill=1)
        for x, y, value, size, color in self.lines:
            pdf.setFont(_font(), size)
            pdf.setFillColor(color)
            pdf.drawString(x, y, value)
        for picture, x, y, w, h in self.pictures:
            if directory is None:
                image = picture.raster(settings, (w, h))
            elif settings.formats == ("pdf",):
                image = picture.raster(settings)
            else:
                image = str(directory / picture.file)
            pdf.drawImage(image, x, y, w, h, mask="auto")
        if directory:
            for key, label, level, y in self.bookmarks:
                pdf.bookmarkPage(key, fit="FitH", top=y)
                pdf.addOutlineEntry(label, key, level=level)

    def preview(self, settings):
        with _LOCK:
            out = io.BytesIO()
            pdf = Canvas(out, pagesize=A4)
            self.draw(pdf, settings)
            pdf.save()
            return out.getvalue()


def write_pdf(path, title, steps, settings, progress=None):
    pages, starts = layout(title, steps, settings)
    with _LOCK:
        pdf = Canvas(str(path), pagesize=A4, pageCompression=1)
        pdf.setTitle(title)
        pdf.setAuthor(settings.author)
        for i, page in enumerate(pages):
            if progress:
                progress(i, len(pages))
            page.draw(pdf, settings, path.parent)
            pdf.showPage()
        pdf.save()
    return len(pages), starts


def layout(title, steps, settings):
    # ReportLab font subsetting uses a global font registry.
    with _LOCK:
        try:
            return _layout(title.strip() or "操作指南", steps, settings)
        except (TTFError, ValueError, TypeError, KeyError, IndexError, OverflowError) as exc:
            raise ValueError(f"PDF 排版失败，未写入导出目录。{exc}") from exc


def _layout(title, steps, settings):
    pages = []
    font = _font()
    dark = settings.template == "dark"
    ink, muted = ("#f1f7f4", "#afc0bb") if dark else ("#182c27", "#526760")
    brand = settings.accent
    y = 0
    bottom = 56
    top = _HEIGHT - _MARGIN
    short_footer = next(
        _lines(settings.footer or settings.byline or title, 9, _CONTENT - 55), ""
    )

    on_cover = False
    continuation = ""

    def offset(width):
        return (
            max(0, _CONTENT - width) * {"left": 0, "center": 0.5, "right": 1}[settings.align]
            if on_cover
            else 0
        )

    def line(x, y, value, size, color):
        pages[-1].lines.append((x, y, value, size, color))

    def new_page():
        nonlocal y
        pages.append(Page())
        y = top
        background = (
            settings.background
            if on_cover and settings.background
            else "#101a1d"
            if dark
            else ""
        )
        if background:
            pages[-1].rectangles.append((background, (0, 0, _WIDTH, _HEIGHT)))
        pages[-1].rectangles.append(
            (
                brand,
                (
                    _MARGIN,
                    _HEIGHT - 28,
                    _CONTENT,
                    3 if settings.template == "professional" else 1,
                ),
            )
        )
        if continuation:
            line(_MARGIN, y - 9, continuation, 9, muted)
            y -= 24
        line(_MARGIN, 28, short_footer, 9, (settings.cover_ink if on_cover else "") or muted)
        line(
            _WIDTH - _MARGIN - 25,
            28,
            f"{len(pages):02d}",
            10,
            (settings.cover_ink if on_cover else "") or muted,
        )

    def reserve(height):
        if y - height < bottom and y < top:
            new_page()

    def paragraph(value, size, color, bar=None):
        nonlocal y
        if not value:
            return
        inset = 12 if bar else 0
        leading = size * 1.55
        lines = list(_lines(value, size, _CONTENT - inset - 2))
        for i, value_line in enumerate(lines):
            # Keep at least two lines together at either end of a paragraph.
            reserve(leading * 2 if len(lines) > 1 and i in (0, len(lines) - 2) else leading)
            if bar:
                pages[-1].rectangles.append((bar, (_MARGIN, y - leading, 3, leading)))
            line(
                _MARGIN + inset + offset(pdfmetrics.stringWidth(value_line, font, size)),
                y - size,
                value_line,
                size,
                color,
            )
            y -= leading
        y -= 7

    def picture(asset, size, label=""):
        nonlocal y
        w, h = size
        reserve(h + (21 if label else 0))
        if label:
            paragraph(label, 9, muted)
        inset = offset(w) if on_cover else (_CONTENT - w) / 2
        pages[-1].pictures.append((asset, _MARGIN + inset, y - h, w, h))
        y -= h + 14

    def branding(file, data, width, limit):
        with Image.open(io.BytesIO(data)) as im:
            asset = Picture(file, im.size, branding=data)
        picture(asset, asset.fit(width, limit))

    on_cover = True
    new_page()
    dedicated = bool(settings.cover or settings.background)
    if dedicated:
        y -= 48
    if settings.logo:
        branding("assets/logo.png", settings.logo, 125, 42)
    paragraph(f"操作指南    /    {len(steps):02d} STEPS", 10, settings.cover_ink or brand)
    paragraph(settings.cover_title or title, 27, settings.cover_ink or ink)
    paragraph(settings.subtitle, 14, settings.cover_ink or muted)
    paragraph(settings.byline, 11, settings.cover_ink or muted)
    if settings.cover:
        y -= 14
        remaining = y - bottom - 14
        branding(
            "assets/cover.jpg",
            settings.cover,
            _CONTENT,
            min(450, remaining) if remaining >= 155 else 450,
        )
    on_cover = False
    if dedicated:
        new_page()
    else:
        y -= 18
    step_pages = []
    chapter = False
    for n, step in enumerate(steps, 1):
        pictures = []
        if cap := step.capture:
            with Image.open(cap.raw) as im:
                for variant, file in step.images(n, settings):
                    focus = variant == View.FOCUS
                    size = settings.image_size(
                        viewport_size(im.size, cap.edits.crop, cap.scale, focus)
                    )
                    pictures.append(Picture(file, size, cap, n, focus))

        name = step.name(n)
        window = cap.window_name if cap else ""
        notice = ""
        color = None
        if step.notice and step.notice_text:
            label, _, color = NOTICES[step.notice]
            notice = label + "   " + step.notice_text
        parts = [
            (step.chapter, 19, ink, brand),
            (f"{n:02d}    {name}", 16, ink, None),
            ("窗口：" + window if window else "", 10, muted, None),
            (step.description.strip(), 11, ink, None),
            (notice, 11, ink, color),
        ]
        text_height = sum(
            7 + size * 1.55 * sum(1 for _ in _lines(t, size, _CONTENT - (14 if bar else 2)))
            for t, size, _, bar in parts
            if t
        )
        pair = len(pictures) == 2
        sizes = [asset.fit(_CONTENT, 490) for asset in pictures]
        labels = ["点击特写" if asset.focus else "全图" if pair else "" for asset in pictures]
        spacing = sum(14 + (21 if label else 0) for label in labels)
        heights = sum(h for _, h in sizes)
        # A pair is one block. Prefer a fresh page to shrinking the block into a
        # sliver, but allow a compact first page below the guide title.
        if pair:
            minimum = min(heights, 410)
            block = text_height + spacing + minimum
            reserve(block if block <= top - bottom else 158)
        else:
            estimate = text_height + spacing + heights
            reserve(estimate if estimate <= top - bottom else min(130, text_height + 60))
        short_name = next(_lines(name, 9, _CONTENT - 100), "")
        continuation = f"步骤 {n:02d}（续）   {short_name}"
        if step.chapter:
            chapter = True
            pages[-1].bookmarks.append((f"chapter-{n}", step.chapter, 0, y))
            paragraph(*parts[0])
        step_pages.append(len(pages))
        pages[-1].bookmarks.append((f"step-{n}", f"{n}. {name}", int(chapter), y))
        for part in parts[1:]:
            paragraph(*part)
        if pair:
            reserve(spacing + minimum)
            ratio = min(1, (y - bottom - spacing) / heights)
            sizes = [(w * ratio, h * ratio) for w, h in sizes]
        elif sizes:
            # A small downscale is preferable to a nearly empty continuation page.
            w, h = sizes[0]
            space = y - bottom - spacing
            if h * 0.8 <= space < h:
                sizes = [(w * space / h, space)]
        for asset, size, label in zip(pictures, sizes, labels):
            picture(asset, size, label)
        continuation = ""
        y -= 15
    if settings.footer and settings.footer != short_footer:
        paragraph(settings.footer, 10, muted)
    return pages, step_pages
