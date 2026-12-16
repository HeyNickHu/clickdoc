"""One numbered collection of rendered images for every selected format."""

import base64
import hashlib
import re
import shutil
from dataclasses import dataclass
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .publication import FORMATS, NOTICES, Publication
from .recorder import Capture, View

_REVIEWER = Path(__file__).parent / "reviewer"
_STYLE = (_REVIEWER / "guide.css").read_text(encoding="utf-8")
_README_STYLE = (_REVIEWER / "readme.css").read_text(encoding="utf-8")
_SCRIPT = (_REVIEWER / "guide.js").read_text(
    encoding="utf-8"
) + "\nconnectGuide(document,window);"
_HASH = base64.b64encode(hashlib.sha256(_SCRIPT.encode()).digest()).decode()
_DEFAULT = Publication()
OUTPUT_NAMES = (*FORMATS.values(), "assets")


@dataclass(frozen=True)
class Step:
    capture: Capture | None
    title: str = ""
    description: str = ""
    view: View = View.FULL
    chapter: str = ""
    notice: str = ""
    notice_text: str = ""

    def name(self, number):
        return self.title.strip() or f"Step {number}"

    def images(self, number, settings):
        if not self.capture:
            return
        views = (View.FULL, View.FOCUS) if self.view == View.BOTH else (self.view,)
        for view in views:
            suffix = "_focus" if view == View.FOCUS and self.view == View.BOTH else ""
            yield view, f"assets/step_{number:02d}{suffix}.{settings.extension}"


def check_output(output: Path, *, create=True) -> None:
    if create:
        output.mkdir(parents=True, exist_ok=True)
    for name in OUTPUT_NAMES:
        path = output / name
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"{name} 已存在，请新建或选择其他文件夹，以免覆盖已有文件。")


def _md(text: str) -> str:
    text = re.sub(r"([\\`*_{}\[\]()#+.!|~\-])", r"\\\1", escape(text, quote=False))
    return "  \n".join(line.strip() for line in text.splitlines())


def _markdown(title, steps, settings):
    if settings.logo:
        yield "![Logo](./assets/logo.png)\n\n"
    yield f"# {_md(settings.cover_title or title)}\n"
    for line in [settings.subtitle, settings.byline]:
        if line:
            yield f"\n{_md(line)}\n"
    if settings.cover:
        yield "\n![封面](./assets/cover.jpg)\n"
    heading = "##"
    for n, step in enumerate(steps, 1):
        if step.chapter:
            yield f"\n## {_md(step.chapter)}\n"
            heading = "###"
        yield f"\n{heading} {n}. {_md(step.name(n))}\n\n"
        if step.capture and step.capture.window_name:
            yield f"窗口：{_md(step.capture.window_name)}\n\n"
        if step.description.strip():
            yield f"{_md(step.description.strip())}\n\n"
        if step.notice and step.notice_text:
            label, alert, _ = NOTICES[step.notice]
            yield f"> [!{alert}]\n> **{label}**\n"
            for line in step.notice_text.splitlines():
                yield f"> {_md(line)}  \n"
            yield "\n"
        for view, path in step.images(n, settings):
            focus = view == View.FOCUS
            label = " · 点击特写" if focus else ""
            if focus and step.view == View.BOTH:
                yield "\n**点击特写**\n\n"
            yield f"![Step {n}{label}](./{path})\n"
    if settings.footer:
        yield f"\n---\n\n{_md(settings.footer)}\n"


def _uri(content, ext):
    mime = "png" if ext == "png" else "jpeg"
    return f"data:image/{mime};base64," + base64.b64encode(content).decode("ascii")


def _html(title, steps, settings, stage=None):
    title = escape(title)
    if stage:
        yield f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'sha256-{_HASH}'; base-uri 'none'">
<title>{title}</title><style>{_STYLE}</style></head><body>"""
    yield f'<div class="manual {settings.template}" style="--brand:{settings.accent}"><div class="layout">'
    yield f'<nav class="toc" aria-label="步骤目录"><strong>{title}</strong><small>目录 / {len(steps):02d} 步</small>'
    grouped = False
    for n, step in enumerate(steps, 1):
        if step.chapter:
            if grouped:
                yield "</details>"
            grouped = True
            yield f"<details open><summary>{escape(step.chapter)}</summary>"
        yield f'<a href="#step-{n}"><span>{n:02d}</span>{escape(step.name(n))}</a>'
    if grouped:
        yield "</details>"
    style = f"text-align:{settings.align}"
    if settings.background:
        style += f";background:{settings.background};--ink:{settings.cover_ink};--dim:{settings.cover_ink};color:var(--ink);padding-inline:5%"
    yield f'</nav><main><header class="align-{settings.align}" style="{style}">'
    if settings.logo:
        yield f'<img class="logo" alt="Logo" src="{_uri(settings.logo, "png")}">'
    yield f'<div class="kicker">操作指南 / {len(steps):02d} STEPS</div><h1>{escape(settings.cover_title) or title}</h1>'
    if settings.subtitle:
        yield f"<p>{escape(settings.subtitle)}</p>"
    if settings.byline:
        yield f'<div class="byline">{escape(settings.byline)}</div>'
    if settings.cover:
        yield f'<img class="cover" alt="封面" src="{_uri(settings.cover, "jpg")}">'
    yield "</header>"
    for n, step in enumerate(steps, 1):
        name = escape(step.name(n))
        if step.chapter:
            yield f"<h3>{escape(step.chapter)}</h3>"
        yield f'<section tabindex="-1" id="step-{n}"><h2><b>{n:02d}</b>{name}</h2>'
        if step.capture and step.capture.window_name:
            yield f"<small>窗口：{escape(step.capture.window_name)}</small>"
        if step.description.strip():
            yield f"<p>{escape(step.description.strip())}</p>"
        if step.notice and step.notice_text:
            label, _, color = NOTICES[step.notice]
            yield f'<aside class="callout" style="--notice:{color}"><strong>{label}</strong><p>{escape(step.notice_text)}</p></aside>'
        for view, path in step.images(n, settings):
            focus = view == View.FOCUS
            label = " · 点击特写" if focus else ""
            if focus and step.view == View.BOTH:
                yield '<div class="detail">点击特写</div>'
            src = f'data-number="{n}" data-view="{view.value}"'
            if stage:
                src = f'src="{_uri((stage / path).read_bytes(), settings.extension)}"'
            yield (
                f'<button type="button" class="shot" aria-haspopup="dialog" aria-label="放大截图 · {name}{label}">'
                f'<img alt="{name}{label}" {src}></button>'
            )
        yield "</section>\n"
    if settings.footer:
        yield f"<footer>{escape(settings.footer)}</footer>"
    yield "</main></div></div>"
    if stage:
        yield f'<script type="text/javascript">{_SCRIPT}</script></body></html>\n'


def _readme_preview(source, steps, settings):
    """Render the actual exported Markdown, resolving only our own image references."""
    from markdown_it import MarkdownIt

    images = {
        "./" + path: {"data-number": str(n), "data-view": view.value}
        for n, step in enumerate(steps, 1)
        for view, path in step.images(n, settings)
    }
    for name, ext, image in (("logo", "png", settings.logo), ("cover", "jpg", settings.cover)):
        if image:
            images[f"./assets/{name}.{ext}"] = {"class": name, "src": _uri(image, ext)}

    parser = MarkdownIt("commonmark", {"html": False}).disable(["link", "autolink"])
    tokens = parser.parse(source)
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            # User punctuation is escaped by _md. Only numbered step headings
            # start with an unescaped number and period.
            number = re.match(r"([0-9]+)\. ", tokens[index + 1].content)
            if number:
                token.attrSet("data-step", number[1])
        if token.type == "blockquote_open":
            # Convert the GitHub alert marker to a styled block, retaining the label.
            content = tokens[index + 2].children
            if content and content[0].content in {
                "[!TIP]",
                "[!IMPORTANT]",
                "[!WARNING]",
                "[!NOTE]",
            }:
                token.attrSet("class", content[0].content[2:-1].lower())
                del content[:2]
        for child in token.children or ():
            if child.type == "image":
                src = child.attrGet("src")
                child.attrs = images[src].copy()
    return parser.renderer.render(tokens, parser.options, {})


def preview_documents(
    title: str, steps: list[Step], settings=_DEFAULT, *, mode="html"
) -> dict[str, str]:
    title = title.strip() or "操作指南"
    source = "".join(_markdown(title, steps, settings))
    if mode == "markdown":
        return {
            "markdown": source,
            "html": _readme_preview(source, steps, settings),
            "style": _README_STYLE,
        }
    return {
        "markdown": source,
        "html": "".join(_html(title, steps, settings)),
        "style": _STYLE,
    }


def _write(stage, title, steps, settings, progress):
    # A PDF-only export consumes annotated pixels directly. Avoid encoding
    # and decoding a second set of full-resolution intermediate PNGs.
    if settings.formats == ("pdf",):
        from .pdf import write_pdf

        def page(i, total):
            if progress:
                progress(
                    (i * (len(steps) + 1)) // total,
                    len(steps) + 2,
                    f"正在生成 PDF 第 {i + 1} / {total} 页",
                )

        write_pdf(stage / FORMATS["pdf"], title, steps, settings, page)
        if progress:
            progress(len(steps) + 1, len(steps) + 2, "正在保存文件")
        return
    assets = stage / "assets"
    assets.mkdir()
    total = len(steps) + len(settings.formats) + 1

    def report(count, label):
        if progress:
            progress(count, total, label)

    for name, content in (("logo.png", settings.logo), ("cover.jpg", settings.cover)):
        if content:
            (assets / name).write_bytes(content)
    for n, step in enumerate(steps, 1):
        report(n - 1, f"正在处理第 {n} / {len(steps)} 步")
        for view, path in step.images(n, settings):
            image = step.capture.render(n, focus=view == View.FOCUS)
            (stage / path).write_bytes(settings.encode(image))
            del image
    for i, fmt in enumerate(settings.formats, len(steps)):
        path = stage / FORMATS[fmt]
        report(i, "正在生成 " + path.name)
        if fmt == "pdf":
            from .pdf import write_pdf

            write_pdf(path, title, steps, settings)
        else:
            with path.open("w", encoding="utf-8") as file:
                file.writelines(
                    _markdown(title, steps, settings)
                    if fmt == "markdown"
                    else _html(title, steps, settings, stage)
                )
    report(total - 1, "正在保存文件")


def export_guide(
    output: Path, title: str, steps: list[Step], settings=_DEFAULT, *, progress=None
) -> None:
    if not steps:
        raise ValueError("请至少保留一个步骤")
    check_output(output)
    with TemporaryDirectory(prefix=".clickdoc-export-", dir=output) as temp:
        stage = Path(temp)
        _write(stage, title.strip() or "操作指南", steps, settings, progress)
        created = []
        assets = output / "assets"
        made_assets = False
        try:
            if "markdown" in settings.formats:
                assets.mkdir()
                made_assets = True
                for path in (stage / "assets").iterdir():
                    path.rename(assets / path.name)
            for fmt in settings.formats:
                name = FORMATS[fmt]
                with (stage / name).open("rb") as source, (output / name).open("xb") as dest:
                    created.append(output / name)
                    shutil.copyfileobj(source, dest)
        except BaseException:
            for path in created:
                path.unlink(missing_ok=True)
            if made_assets:
                shutil.rmtree(assets)
            raise
    if progress:
        total = len(steps) + len(settings.formats) + 1
        progress(total, total, "已完成")
