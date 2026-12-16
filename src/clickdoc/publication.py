"""Portable publication settings. Never accept URLs, filesystem paths or arbitrary CSS."""

import base64
import io
import re
from dataclasses import dataclass

from PIL import Image

FORMATS = {"markdown": "README.md", "html": "guide.html", "pdf": "guide.pdf"}
THEMES = {"minimal": "#11614c", "professional": "#2058ad", "dark": "#68dcb9"}
NOTICES = {
    "tip": ("提示", "TIP", "#3672cf"),
    "note": ("注意", "IMPORTANT", "#b7750b"),
    "warning": ("警告", "WARNING", "#cf4145"),
    "success": ("成功", "NOTE", "#16815d"),
}


def text(data, key, limit=240):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"请检查 {key}（最多 {limit} 字）")
    value.encode("utf-8")
    return value.strip()


def branding_image(data, key):
    encoded = text(data, key, 2_000_000)
    if not encoded:
        return b""
    try:
        raw = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG"]) as image:
            if image.width > 2400 or image.height > 2400:
                raise ValueError("封面或 Logo 尺寸过大")
            # Re-encode pixels only, stripping metadata and any trailing bytes.
            clean = image.convert("RGBA" if key == "logo" else "RGB")
            clean.info.clear()
            out = io.BytesIO()
            if key == "logo":
                clean.save(out, "PNG")
            else:
                clean.save(out, "JPEG", quality=92)
            return out.getvalue()
    except (Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ValueError("无效的封面或 Logo 图片") from exc


@dataclass(frozen=True)
class Publication:
    template: str = "minimal"
    accent: str = THEMES["minimal"]
    formats: tuple[str, ...] = ("markdown", "html")
    quality: int = 100
    width: int = 0
    author: str = ""
    version: str = ""
    footer: str = ""
    subtitle: str = ""
    logo: bytes = b""
    cover: bytes = b""
    cover_title: str = ""
    background: str = ""
    align: str = "left"

    @property
    def cover_ink(self):
        if not self.background:
            return ""
        r, g, b = (int(self.background[i : i + 2], 16) for i in (1, 3, 5))
        return "#ffffff" if r * 299 + g * 587 + b * 114 < 143000 else "#101a1d"

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict):
            raise TypeError("文档设置无效")
        template = text(data, "template") or "minimal"
        accent = text(data, "accent") or THEMES.get(template, "")
        if template not in THEMES or not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
            raise ValueError("模板或主题色无效")
        background = text(data, "background")
        align = text(data, "align") or "left"
        if (background and not re.fullmatch(r"#[0-9a-fA-F]{6}", background)) or align not in (
            "left",
            "center",
            "right",
        ):
            raise ValueError("封面背景或对齐方式无效")
        formats = data.get("formats", list(cls.formats))
        if (
            not isinstance(formats, list)
            or not formats
            or any(not isinstance(f, str) or f not in FORMATS for f in formats)
            or len(set(formats)) != len(formats)
        ):
            raise ValueError("请至少选择一种有效的导出格式")
        quality, width = data.get("quality", 100), data.get("width", 0)
        if type(quality) is not int or not 50 <= quality <= 100:
            raise ValueError("图片质量必须为 50–100")
        if type(width) is not int or (width != 0 and not 320 <= width <= 8192):
            raise ValueError("图片最大宽度必须为 320–8192 或 0（原图）")
        return cls(
            template,
            accent,
            tuple(formats),
            quality,
            width,
            text(data, "author"),
            text(data, "version"),
            text(data, "footer"),
            text(data, "subtitle"),
            branding_image(data, "logo"),
            branding_image(data, "cover"),
            text(data, "coverTitle"),
            background,
            align,
        )

    @property
    def byline(self):
        return "  ·  ".join(filter(None, [self.author, self.version]))

    @property
    def extension(self):
        return "png" if self.quality == 100 else "jpg"

    def image_size(self, size):
        w, h = size
        if self.width and w > self.width:
            return self.width, max(1, round(h * self.width / w))
        return size

    def encode(self, image):
        size = self.image_size(image.size)
        if image.size != size:
            image = image.resize(size, Image.Resampling.LANCZOS)
        out = io.BytesIO()
        if self.quality == 100:
            image.save(out, "PNG")
        else:
            image.save(out, "JPEG", quality=self.quality, subsampling=0)
        return out.getvalue()
