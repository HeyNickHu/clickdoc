import base64
import re

import pytest
from PIL import Image, ImageChops

from clickdoc.exporter import Step, export_guide


def test_delete_renumber_escape_and_embed(tmp_path, captures):
    output = tmp_path / "guide"
    steps = [
        Step(captures[2], '<a href="xxx">', "打开\n<script>alert(1)</script>"),
        Step(captures[0]),
    ]
    export_guide(output, "标题 & <b>", steps)
    md = (output / "README.md").read_text(encoding="utf-8")
    page = (output / "guide.html").read_text(encoding="utf-8")
    assert "./assets/step_01.png" in md and "./assets/step_02.png" in md
    assert "## 2. Step 2" in md and "打开  \n" in md
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert "标题 &amp; &lt;b&gt;" in page and "&lt;a href=&quot;xxx&quot;&gt;" in page
    assert "窗口 &lt;2&gt; &amp; 测试" in page
    assert "assets/" not in page
    embedded = re.findall(r'src="data:image/png;base64,([^"]+)"', page)
    assert len(embedded) == 2
    assert sorted(p.name for p in (output / "assets").iterdir()) == [
        "step_01.png",
        "step_02.png",
    ]
    for i, step in enumerate(steps, 1):
        png = output / f"assets/step_{i:02d}.png"
        assert base64.b64decode(embedded[i - 1], validate=True) == png.read_bytes()
        with Image.open(png) as im:
            assert not ImageChops.difference(im, step.capture.render(i)).getbbox()


def test_protect_existing_files_and_rollback(tmp_path, captures):
    output = tmp_path / "test"
    captures[-1].raw.unlink()
    with pytest.raises(FileNotFoundError):
        export_guide(output, "test", [Step(c) for c in captures])
    assert not list(output.iterdir())
    (output / "README.md").write_text("keep me")
    with pytest.raises(FileExistsError):
        export_guide(output, "test", [Step(captures[0])])
    assert (output / "README.md").read_text() == "keep me"


def test_full_focus_and_both(tmp_path):
    from clickdoc.recorder import Capture, View

    raw = tmp_path / "raw.png"
    Image.new("RGB", (1800, 1200), "white").save(raw)
    c = Capture(raw, 1799, 1199, 2, "Window")
    out = tmp_path / "guide"
    export_guide(
        out, "Modes", [Step(c, view=mode) for mode in (View.FULL, View.FOCUS, View.BOTH)]
    )
    page = (out / "guide.html").read_text(encoding="utf-8")
    embedded = re.findall(r'src="data:image/png;base64,([^"]+)"', page)
    paths = re.findall(
        r"\((\./assets/[^)]+)\)", (out / "README.md").read_text(encoding="utf-8")
    )
    assert paths == [
        "./assets/step_01.png",
        "./assets/step_02.png",
        "./assets/step_03.png",
        "./assets/step_03_focus.png",
    ]
    for path, data, number, focus in zip(
        paths, embedded, [1, 2, 3, 3], [False, True, False, True], strict=True
    ):
        assert base64.b64decode(data) == (out / path).read_bytes()
        with Image.open(out / path) as im:
            assert im.size == ((960, 540) if focus else (1800, 1200))
            assert not ImageChops.difference(im, c.render(number, focus=focus)).getbbox()
            if focus:
                assert im.getpixel((959 - 37, 539))[1] < 100
