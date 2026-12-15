"""Write both formats from one set of freshly numbered images."""

import base64
import re
import shutil
from dataclasses import dataclass
from html import escape
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from .recorder import Capture, View


@dataclass(frozen=True)
class Step:
    capture: Capture
    title: str = ""
    description: str = ""
    view: View = View.FULL


def check_output(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for name in ("README.md", "guide.html", "assets"):
        path = output / name
        if path.exists() or path.is_symlink():
            raise FileExistsError(
                f"{path} 已存在。请用 -o 指定新的输出目录，以免覆盖已有文件。"
            )


def _md(text: str) -> str:
    # Treat edits as plain text, including embedded image/link syntax.
    text = re.sub(r"([\\`*_{}\[\]()#+.!|~\-])", r"\\\1", escape(text, quote=False))
    return "  \n".join(line.strip() for line in text.splitlines())


_STYLE = """
:root {color:#182522;background:#fafaf8;font:17px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
body {max-width:1600px;margin:3vw auto;padding:0 3%;overflow-wrap:anywhere}
header {border-bottom:3px solid #182522}
section {padding:2em 0;border-bottom:1px solid #d5dbd9;break-inside:avoid}
h1,h2 {line-height:1.3;margin:0 0 .6em}
small {color:#57645f}
b {color:#ba2331;font:600 14px monospace;letter-spacing:.08em;margin-right:1em}
p {white-space:pre-wrap}
.shot {display:block;margin-top:1em;cursor:zoom-in;position:relative}
.shot input {position:absolute;opacity:0;width:1px;height:1px}
.shot input:focus-visible ~ .frame {outline:3px solid #12664e}
.detail {font-size:14px;color:#57645f;margin:1.4em 0 0}
.hint {display:block;text-align:right;color:#12664e;font-size:14px;margin-bottom:.5em}
.hint::after {content:"查看原始尺寸 ↗"}
.frame {display:block;overflow:auto;border:1px solid #d5dbd9;border-radius:8px}
img {display:block;width:auto;max-width:100%;height:auto;margin:auto}
@media screen {
  input:checked ~ .frame {max-height:85vh;cursor:zoom-out}
  input:checked ~ .frame img {max-width:none}
  input:checked ~ .hint::after {content:"适应页面 ↙"}
}
@media print {.hint,.shot input {display:none}}
"""


def _zoomable(image: str) -> str:
    return (
        '<label class="shot"><input type="checkbox" aria-label="按原始尺寸显示截图">'
        f'<span class="hint"></span><span class="frame">{image}</span></label>'
    )


def _documents(md, page, title: str, steps: list[Step], stage: Path | None):
    """Use identical markup for live preview and export. Preview loads PNGs on demand."""
    title = title.strip() or "操作指南"
    md.write(f"# {_md(title)}\n")
    if stage:
        page.write(f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>{escape(title)}</title><style>{_STYLE}</style></head><body>""")
    page.write(f"<header><h1>{escape(title)}</h1></header><main>\n")
    for number, step in enumerate(steps, 1):
        name = step.title.strip() or f"Step {number}"
        desc = step.description.strip()
        window = step.capture.window_name
        md.write(f"\n## {number}. {_md(name)}\n\n")
        if window:
            md.write(f"窗口：{_md(window)}\n\n")
        if desc:
            md.write(f"{_md(desc)}\n\n")
        page.write(f"<section><h2><b>{number:02d}</b>{escape(name)}</h2>")
        if window:
            page.write(f"<small>窗口：{escape(window)}</small>")
        if desc:
            page.write(f"<p>{escape(desc)}</p>")
        views = (View.FULL, View.FOCUS) if step.view == View.BOTH else (step.view,)
        for variant in views:
            focus = variant == View.FOCUS
            suffix = "_focus" if focus and step.view == View.BOTH else ""
            path = f"./assets/step_{number:02d}{suffix}.png"
            label = " · 点击特写" if focus else ""
            if suffix:
                md.write("\n**点击特写**\n\n")
                page.write('<div class="detail">点击特写</div>')
            md.write(f"![Step {number}{label}]({path})\n")
            if stage:
                step.capture.render(number, focus=focus).save(stage / path)
                data = base64.b64encode((stage / path).read_bytes()).decode("ascii")
                source = f'src="data:image/png;base64,{data}"'
            else:
                source = f'data-number="{number}" data-view="{variant.value}"'
            page.write(_zoomable(f'<img alt="{escape(name)}{label}" {source}>'))
        page.write("</section>\n")
    page.write("</main>")
    if stage:
        page.write("</body></html>\n")


def preview_documents(title: str, steps: list[Step]) -> dict[str, str]:
    md, page = StringIO(), StringIO()
    _documents(md, page, title, steps, None)
    return {"markdown": md.getvalue(), "html": page.getvalue(), "style": _STYLE}


def _write(stage: Path, title: str, steps: list[Step]) -> None:
    (stage / "assets").mkdir()
    with (
        (stage / "README.md").open("w", encoding="utf-8") as md,
        (stage / "guide.html").open("w", encoding="utf-8") as page,
    ):
        _documents(md, page, title, steps, stage)


def export_guide(output: Path, title: str, steps: list[Step]) -> None:
    if not steps:
        raise ValueError("请至少保留一个步骤")
    check_output(output)
    with TemporaryDirectory(prefix=".clickdoc-export-", dir=output) as temp:
        stage = Path(temp)
        _write(stage, title.strip() or "操作指南", steps)
        # Publish only complete documents. Never delete files from earlier sessions.
        assets = output / "assets"
        assets.mkdir()
        created = [assets]
        try:
            for name in ("README.md", "guide.html"):
                with (output / name).open("xb") as dest, (stage / name).open("rb") as source:
                    created.append(output / name)
                    shutil.copyfileobj(source, dest)
            for path in (stage / "assets").iterdir():
                path.rename(assets / path.name)
        except BaseException:
            for path in created[1:]:
                path.unlink(missing_ok=True)
            shutil.rmtree(assets)
            raise
