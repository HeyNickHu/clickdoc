import base64
import io
import re
from dataclasses import replace

import pytest
from PIL import Image
from typer.testing import CliRunner

from clickdoc import cli
from clickdoc.document import _parse
from clickdoc.editing import parse_edits
from clickdoc.exporter import Step, export_guide, preview_documents
from clickdoc.projects import Library, available_output
from clickdoc.publication import Publication
from clickdoc.recorder import View
from clickdoc.reviewer.delivery import Delivery


def test_shared_assets_branding_and_escaping(tmp_path, captures):
    c = captures[0]
    Image.new("RGB", (1280, 800), "white").save(c.raw)
    raw = io.BytesIO()
    Image.new("RGB", (120, 50), "blue").save(raw, "PNG")
    logo = base64.b64encode(raw.getvalue() + b"hidden-data").decode()
    options = Publication.parse(
        {
            "template": "professional",
            "accent": "#814790",
            "quality": 85,
            "width": 640,
            "author": "<b>",
            "version": "v1.2",
            "footer": "</footer>",
            "subtitle": "<script>alert(1)</script>",
            "cover": logo,
            "logo": logo,
        }
    )
    edits = parse_edits(
        {"marks": [{"kind": "mask", "hidden": True, "points": [0, 0, 120, 130]}]}, (1280, 800)
    )
    steps = [
        Step(None, "准备", chapter="A<script>", notice="tip", notice_text="先看"),
        Step(
            replace(c, edits=edits),
            view=View.BOTH,
            notice="warning",
            notice_text="</aside>\n# 新标题",
        ),
    ]
    path = tmp_path / "new"
    progress = []
    export_guide(path, "示例", steps, options, progress=lambda *args: progress.append(args))
    assert progress[0][0] == 0 and progress[-1][0] == progress[-1][1]
    assert [p[0] for p in progress] == sorted(p[0] for p in progress)
    md = (path / "README.md").read_text(encoding="utf-8")
    assert md == preview_documents("示例", steps, options)["markdown"]
    readme = preview_documents("示例", steps, options, mode="markdown")
    assert md == readme["markdown"]
    body = readme["html"]
    assert "<script>" not in body and "&lt;script&gt;" in body
    assert '<h3 data-step="2">2. Step 2</h3>' in body
    assert 'data-view="focus"' in body and 'data-view="full"' in body
    assert 'src="./assets/' not in body and 'class="warning"' in body
    assert "## A&lt;script&gt;" in md and "### 2. Step 2" in md
    assert "> [!WARNING]" in md and "> \\# 新标题" in md
    page = (path / "guide.html").read_text(encoding="utf-8")
    assert "<script>" not in page and "&lt;/aside&gt;" in page
    assert "professional" in page and 'href="#step-2"' in page
    assert "查看原始尺寸" not in page and 'class="hint"' not in page
    assert page.count('class="shot"') == 2
    assert "查看原始尺寸" not in preview_documents("示例", steps, options)["style"]
    images = re.findall(r'src="data:image/\w+;base64,([^"]+)"', page)
    files = ["logo.png", "cover.jpg", "step_02.jpg", "step_02_focus.jpg"]
    assert len(images) == len(files)
    for encoded, name in zip(images, files, strict=True):
        rendered = (path / "assets" / name).read_bytes()
        assert base64.b64decode(encoded) == rendered
        assert b"hidden-data" not in rendered
    with Image.open(path / "assets" / "step_02.jpg") as im:
        assert im.size == (640, 400) and max(im.getpixel((20, 20))) < 40
    with Image.open(path / "assets" / "step_02_focus.jpg") as im:
        assert im.size == (480, 270)


@pytest.mark.parametrize(
    "invalid",
    [
        {"template": "external"},
        {"accent": "red;url(x)"},
        {"formats": []},
        {"formats": "markdown"},
        {"formats": ["../example"]},
        {"formats": ["pdf", "pdf"]},
        {"width": -1},
        {"width": True},
        {"quality": 30},
        {"author": 123},
        {"cover": "https://example.org"},
        {"logo": "abcd"},
    ],
)
def test_invalid_options(invalid):
    with pytest.raises(ValueError):
        Publication.parse(invalid)


def test_invalid_notice(captures):
    with pytest.raises(ValueError):
        _parse(
            {
                "title": "x",
                "steps": [{"id": 0, "title": "", "description": "", "notice": "bad"}],
            },
            captures,
        )


def test_pdf_only_and_cli_override(tmp_path, captures):
    lib = Library()
    pid = lib.create("中文标题", captures[:1])
    draft = lib.read(pid)["draft"]
    draft["doc"]["publication"] = {"formats": ["pdf"], "template": "dark"}
    draft["doc"]["steps"][0].update(
        chapter="第一章", notice="success", noticeText="完成", description="很长的说明 " * 1900
    )
    draft["revision"] = 2
    lib.save(pid, draft, 1)
    dest = lib.export(pid, tmp_path / "one")
    assert [p.name for p in dest.iterdir()] == ["guide.pdf"]
    pdf = (dest / "guide.pdf").read_bytes()
    assert pdf.startswith(b"%PDF-") and b"/Outlines" in pdf
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) > 1
    assert available_output(dest) != dest
    with pytest.raises(FileExistsError):
        lib.export(pid, dest)
    result = CliRunner().invoke(
        cli.app, ["export", pid, "-f", "html", "-o", str(tmp_path / "two"), "--quality", "85"]
    )
    assert result.exit_code == 0, result.output
    assert [p.name for p in (tmp_path / "two").iterdir()] == ["guide.html"]
    assert "image/jpeg;base64," in (tmp_path / "two/guide.html").read_text(encoding="utf-8")
    assert lib.read(pid)["draft"] == draft


def test_pdf_failure_is_atomic(tmp_path, monkeypatch, captures):
    def fail(*_args):
        raise OSError("disk full")

    monkeypatch.setattr("clickdoc.pdf.write_pdf", fail)
    target = tmp_path / "guide"
    with pytest.raises(OSError):
        export_guide(target, "test", [Step(captures[0])], Publication(formats=("html", "pdf")))
    assert not list(target.iterdir())


def test_local_actions_reject_unrelated_or_replaced_files(tmp_path):
    delivery = Delivery()
    path = tmp_path / "guide.html"
    path.write_text("original")
    result = delivery.result(tmp_path, ["html"])
    with pytest.raises(ValueError):
        delivery.launch(str(path), "open")
    path.rename(tmp_path / "old")
    path.write_text("changed")
    with pytest.raises(ValueError):
        delivery.launch(result["files"][0]["key"], "open")


def test_markdown_preview_keeps_arbitrary_input_inert(captures):
    value = '![隐私](https://example.invalid/image) <img src="x" onerror="alert()">'
    preview = preview_documents(
        "标题",
        [Step(captures[0], value, value, notice="success", notice_text=value)],
        mode="markdown",
    )
    assert preview["html"].count("<img ") == 1
    assert 'src="https:' not in preview["html"]
    assert 'data-number="1"' in preview["html"] and "&lt;img" in preview["html"]


def test_pdf_preview_pages_and_invalid_tokens(captures):
    delivery = Delivery()
    proof = delivery.pdf("测试", [Step(captures[0], title="第一个步骤")], Publication())
    key = proof["pdf"]
    assert 1 <= proof["starts"][0] <= proof["count"]
    with Image.open(io.BytesIO(delivery.page(key, proof["starts"][0]))) as image:
        assert image.width > 1000
        assert abs(image.width / image.height - 210 / 297) < 0.01
    assert delivery.page(key, 0) is None
    assert delivery.page(key, proof["count"] + 1) is None
    assert delivery.page("invalid", 1) is None


def test_pdf_renders_only_the_requested_page_and_reuses_it(captures, monkeypatch):
    from clickdoc.recorder import Capture

    for cap in captures:
        Image.new("RGB", (1440, 900), "white").save(cap.raw)
    steps = [Step(c, view=View.BOTH) for c in captures]
    settings = Publication()
    delivery = Delivery()
    calls = []
    render = Capture.render

    def spy(self, number, **kwargs):
        calls.append((number, kwargs["focus"]))
        return render(self, number, **kwargs)

    monkeypatch.setattr(Capture, "render", spy)
    proof = delivery.pdf("演示", steps, settings)
    assert not calls
    assert proof["starts"] == [1, 2, 3] and proof["count"] == 3
    page = delivery.page(proof["pdf"], 2)
    assert delivery.pdf("演示", steps, settings) == proof
    assert delivery.page(proof["pdf"], 2) == page
    assert calls == [(2, False), (2, True)]
    steps[1] = replace(steps[1], title="已修改")
    assert delivery.pdf("演示", steps, settings)["pdf"] != proof["pdf"]
    assert delivery.pdf("演示", steps, replace(settings, width=960))["pdf"] != proof["pdf"]


@pytest.mark.parametrize(
    "size,description",
    [((1440, 900), "说明"), ((720, 1680), "长说明" * 2000), ((1920, 360), "短横图")],
)
def test_pdf_keeps_both_views_together(tmp_path, captures, size, description):
    import pypdfium2 as pdfium

    from clickdoc.pdf import layout

    cap = captures[0]
    Image.new("RGB", size, "yellow").save(cap.raw)
    steps = [
        Step(
            cap,
            "操作演示",
            description,
            View.BOTH,
            chapter="准备工作",
            notice="tip",
            notice_text="提示",
        )
    ]
    settings = Publication(formats=("pdf",), width=800)
    pages, starts = layout("示例", steps, settings)
    illustrated = [page for page in pages if page.pictures]
    assert len(illustrated) == 1
    page = illustrated[0]
    assert len(page.pictures) == 2
    assert page.pictures[0][2] > page.pictures[1][2] + page.pictures[1][4]
    for asset, x, y, w, h in page.pictures:
        assert x >= 44 and y >= 56 and x + w < 551 and y + h < 800
        assert w / h == pytest.approx(asset.size[0] / asset.size[1])
    if len(description) < 20:
        assert starts == [1] and len(pages) == 1
    output = tmp_path / "check"
    export_guide(output, "示例", steps, settings)
    with pdfium.PdfDocument((output / "guide.pdf").read_bytes()) as doc:
        assert len(doc) == len(pages)
        last = doc[len(doc) - 1]
        images = list(last.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]))
        assert len(images) == 2
        for obj, (asset, *_) in zip(images, page.pictures):
            bitmap = obj.get_bitmap()
            try:
                assert (bitmap.width, bitmap.height) == asset.size
            finally:
                bitmap.close()
