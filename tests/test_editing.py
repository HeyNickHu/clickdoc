import base64
import re
from dataclasses import replace

import pytest
from PIL import Image, ImageChops, ImageColor
from PIL.PngImagePlugin import PngInfo

from clickdoc.editing import MASK, parse_edits
from clickdoc.exporter import Step, export_guide, preview_documents
from clickdoc.recorder import Capture
from clickdoc.reviewer.server import _parse


def test_redaction_covers_full_focus_and_embedded_images(tmp_path):
    raw = tmp_path / "source.png"
    source = Image.new("RGB", (1200, 800), "white")
    source.paste("orange", (0, 0, 100, 800))
    source.paste("magenta", (600, 300, 650, 330))
    info = PngInfo()
    info.add_text("secret", "private value")
    source.save(raw, pnginfo=info)
    original = raw.read_bytes()
    capture = Capture(raw, 150, 600, 1, "Private window")
    body = {
        "title": "Demo <test>",
        "steps": [
            {
                "id": 0,
                "title": "Example",
                "description": "<script>",
                "view": "both",
                "window": "",
                "point": [520, 350],
                "edits": {
                    "crop": [100, 100, 1000, 730],
                    "marks": [
                        {"kind": "mask", "points": [600, 300, 650, 330]},
                        {"kind": "text", "points": [601, 306], "text": "XYZ"},
                    ],
                },
            }
        ],
    }
    title, steps = _parse(body, [capture])
    preview = preview_documents(title, steps)
    out = tmp_path / "guide"
    export_guide(out, title, steps)
    assert raw.read_bytes() == original
    assert capture.x == 150 and capture.edits.crop is None
    assert (out / "README.md").read_text(encoding="utf-8") == preview["markdown"]
    html = (out / "guide.html").read_text(encoding="utf-8")
    assert "Private window" not in html + preview["markdown"]
    assert "&lt;script&gt;" in preview["html"] and "<script>" not in preview["html"]
    data = re.findall('src="data:image/png;base64,([^"]+)"', html)
    assert len(data) == 2
    for i, (name, size, x, y) in enumerate(
        [
            ("step_01.png", (900, 630), 500, 200),
            ("step_01_focus.png", (480, 270), 320, 85),
        ]
    ):
        path = out / "assets" / name
        assert path.read_bytes() == base64.b64decode(data[i])
        with Image.open(path) as im:
            assert im.size == size and "secret" not in im.info
            patch = im.crop((x, y, x + 50, y + 30))
            assert patch.getcolors() == [(1500, ImageColor.getrgb(MASK))]
            assert im.getpixel((0, 0)) == (255, 255, 255)
            assert not ImageChops.difference(
                im, steps[0].capture.render(1, focus=bool(i))
            ).getbbox()
            # The moved click, including the cropped focus view, remains registered.
            cx, cy = ((420, 250), (240, 135))[i]
            assert im.getpixel((cx - 18, cy))[1] < 85


@pytest.mark.parametrize(
    "mark",
    [
        {"kind": "mask", "points": [0, 0, 50, 30]},
        {"kind": "rect", "points": [25, 25, 180, 140]},
        {"kind": "arrow", "points": [150, 150, 60, 20]},
        {"kind": "ellipse", "points": [110, 20, 240, 120]},
        {"kind": "brush", "points": [150, 30]},
        {"kind": "brush", "points": [50, 110, 150, 40, 160, 160, 200, 20]},
        {"kind": "text", "points": [230, 156], "text": "点击 OK"},
    ],
)
def test_annotations_are_non_destructive(captures, mark):
    c = captures[1]
    edits = parse_edits({"marks": [mark]}, (320, 180))
    before = c.render(None)
    edited = replace(c, edits=edits).render(None)
    assert ImageChops.difference(before, edited).getbbox()
    assert not ImageChops.difference(before, c.render(None)).getbbox()


@pytest.mark.parametrize(
    "change",
    [
        {"point": [1, float("nan")]},
        {"point": [-1, 10]},
        {"point": [10, 10], "edits": {"crop": [20, 20, 200, 100]}},
        {"edits": {"crop": [0, 0, 321, 180]}},
        {"edits": {"crop": [2, 2, 2, 2]}},
        {"edits": {"marks": [{"kind": "mask", "points": [5, 5, 4, 4]}]}},
        {"edits": {"marks": [{"kind": "mask", "points": [True, 0, 5, 5]}]}},
        {"edits": {"marks": [{"kind": "unknown", "points": [1, 2, 3, 4]}]}},
        {"edits": {"marks": [{"kind": "text", "points": [0, 0], "text": "x" * 121}]}},
        {"edits": {"marks": [{}] * 101}},
    ],
)
def test_invalid_edit_rejects_whole_document(captures, change):
    item = {"id": 0, "title": "", "description": "", **change}
    with pytest.raises(ValueError):
        _parse({"title": "Draft", "steps": [item]}, captures)


@pytest.mark.parametrize("percent", [0, 50, 100, 200, 300])
def test_ring_size_in_full_and_focus(tmp_path, percent):
    raw = tmp_path / "ring.png"
    image = Image.new("RGB", (1500, 900), "white")
    image.save(raw)
    capture = Capture(raw, 750, 450, 2, "")
    edits = parse_edits({"ring": percent}, image.size)
    edited = replace(capture, edits=edits)
    for focus in (False, True):
        result = edited.render(1, focus=focus)
        assert result.size == ((960, 540) if focus else image.size)
        if not percent:
            assert result.getcolors() == [(result.width * result.height, (255, 255, 255))]
            continue
        x, y = result.width // 2, result.height // 2
        radius = round(40 * percent / 100)
        assert result.getpixel((x - radius + 3, y))[1] < 75
        assert result.getpixel((x, y)) == (255, 255, 255)
        assert result.getpixel((x - radius - 6, y)) == (255, 255, 255)
    assert capture.edits.ring == 100


@pytest.mark.parametrize("bad", [-1, True, 0.1, 49, 301, "100", None])
def test_invalid_ring_size_rejected(bad):
    with pytest.raises(ValueError):
        parse_edits({"ring": bad}, (100, 100))


def test_label_hit_box_uses_clamped_coordinates(captures):
    capture = captures[1]
    marks = [{"kind": "text", "points": [319, 179], "text": "Two\nlines"}]
    edited = replace(capture, edits=parse_edits({"marks": marks}, (320, 180)))
    boxes = {}
    edited.render(None, label_boxes=boxes)
    x, y, u, v = boxes[0]
    assert 0 <= x < 319 and 0 <= y < 179 and (u, v) == (320, 180)


@pytest.mark.parametrize(
    "mark",
    [
        {"kind": "brush", "points": []},
        {"kind": "brush", "points": [10, 20, 25]},
        {"kind": "brush", "points": [1, 0, 320, 2]},
        {"kind": "brush", "points": [10, 20] * 8193},
        {"kind": "ellipse", "points": [1, 20, 1, 32]},
        {"kind": "text", "points": [30, 30], "text": "x", "size": 401},
        {"kind": "text", "points": [30, 30], "text": "x", "size": False},
    ],
)
def test_reject_bad_mark_geometry(mark):
    with pytest.raises(ValueError):
        parse_edits({"marks": [mark]}, (320, 180))


def test_scaled_text_and_stroke_under_mask(captures):
    boxes = []
    for size in (75, 200):
        marks = [
            {"kind": "mask", "points": [140, 130, 170, 158]},
            {"kind": "text", "points": [5, 5], "text": "Click", "size": size},
            {"kind": "brush", "points": [50, 140, 220, 140], "size": size},
        ]
        edited = replace(captures[1], edits=parse_edits({"marks": marks}, (320, 180)))
        labels = {}
        image = edited.render(None, label_boxes=labels)
        boxes.append(labels[1])
        assert image.getpixel((150, 140)) == ImageColor.getrgb(MASK)
        assert image.getpixel((100, 140)) == (237, 36, 54)
        assert (image.getpixel((100, 143)) == (237, 36, 54)) == (size == 200)
    assert boxes[0][2] < boxes[1][2] and boxes[0][3] < boxes[1][3]


def test_transparent_text_in_export(captures, tmp_path):
    original = captures[1]
    mark = {"kind": "text", "points": [15, 20], "text": "ABC  XYZ"}
    edits = parse_edits({"marks": [mark], "ring": 0}, (320, 180))
    capture = replace(original, edits=edits)
    boxes = {}
    base = original.render(None)
    rendered = capture.render(None, label_boxes=boxes)
    left, top, right, bottom = boxes[0]
    assert rendered.getpixel((left + 2, top + 2)) == base.getpixel((left + 2, top + 2))
    assert rendered.getpixel((right - 2, bottom - 2)) == base.getpixel((right - 2, bottom - 2))
    assert ImageChops.difference(rendered, base).getbbox()
    colors = {c for _, c in rendered.getcolors(100000)}
    assert (237, 36, 54) in colors
    assert (18, 79, 65) not in colors
    export_guide(tmp_path / "text", "Demo", [Step(capture)])
    with Image.open(tmp_path / "text/assets/step_01.png") as saved:
        assert not ImageChops.difference(saved, rendered).getbbox()


@pytest.mark.parametrize("kind", ["rect", "ellipse", "arrow", "brush"])
def test_line_style_at_retina_scale(captures, kind):
    capture = replace(captures[0], scale=2)
    counts = []
    for width in (2, 9):
        mark = {"kind": kind, "points": [25, 30, 255, 140], "color": "#2563eb", "stroke": width}
        edits = parse_edits({"marks": [mark]}, (320, 180))
        result = replace(capture, edits=edits).render(None)
        counts.append(
            sum(count for count, color in result.getcolors() if color == (37, 99, 235))
        )
    assert counts[1] > 2 * counts[0] > 0


def test_label_and_ring_contrast_and_opaque_mask(captures):
    marks = [
        {"kind": "text", "color": "#ffffff", "points": [0, 0], "text": "Hello"},
        {"kind": "mask", "points": [5, 40, 50, 70], "color": "#ffffff"},
    ]
    edits = parse_edits({"marks": marks, "ringColor": "#2563eb"}, (320, 180))
    img = replace(captures[0], edits=edits).render(1)
    colors = {c for _, c in img.crop((0, 0, 100, 40)).getcolors(10000)}
    assert {(255, 255, 255), ImageColor.getrgb(MASK)} <= colors
    assert img.getpixel((10, 45)) == ImageColor.getrgb(MASK)
    assert img.getpixel((122, 90))[2] > 180


@pytest.mark.parametrize(
    "bad",
    [{"stroke": True}, {"stroke": 0}, {"stroke": 20}, {"color": "transparent"}, {"color": []}],
)
def test_invalid_mark_style(bad):
    with pytest.raises(ValueError):
        parse_edits({"marks": [{"kind": "brush", "points": [5, 10], **bad}]}, (320, 180))


def test_invalid_ring_color():
    with pytest.raises(ValueError):
        parse_edits({"ringColor": "transparent"}, (320, 180))


def test_layer_order_and_visibility(captures):
    mask = {"kind": "mask", "points": [80, 30, 200, 150], "hidden": True}
    stroke = {"kind": "brush", "points": [20, 90, 224, 90], "color": "#2563eb", "locked": True}

    def paint(index, hidden=False, ring_hidden=False):
        edits = parse_edits(
            {
                "marks": [mask, dict(stroke, hidden=hidden)],
                "ringIndex": index,
                "ringHidden": ring_hidden,
                "crop": [10, 10, 280, 170],
            },
            (320, 180),
        )
        return replace(captures[1], edits=edits).render(1, focus=True)

    assert paint(0).getpixel((112, 80)) == ImageColor.getrgb("#2563eb")
    assert paint(0, True).getpixel((112, 80)) == ImageColor.getrgb(MASK)
    red, green, blue = paint(2, True).getpixel((112, 80))
    assert red > 200 and max(green, blue) < 90  # Antialiased ring.
    assert paint(2, True, True).getpixel((112, 80)) == ImageColor.getrgb(MASK)
    assert paint(1, True).getpixel((40, 80)) == ImageColor.getrgb("green")


@pytest.mark.parametrize(
    "invalid",
    [
        {"ringHidden": 1},
        {"ringLocked": "yes"},
        {"ringIndex": True},
        {"ringIndex": -1},
        {"ringIndex": 1},
        {"marks": [{"kind": "rect", "points": [1, 1, 3, 3], "locked": []}]},
        {"marks": [{"kind": "mask", "points": [1, 1, 3, 3], "hidden": "false"}]},
    ],
)
def test_invalid_layer_options(invalid):
    with pytest.raises(ValueError):
        parse_edits(invalid, (10, 10))
