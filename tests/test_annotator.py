import pytest
from PIL import Image, ImageChops

from clickdoc.annotator import annotate_click


@pytest.mark.parametrize("scale", [1, 2])
def test_marker_is_scaled_and_preserves_source(scale):
    image = Image.new("RGB", (400, 400), "#646464")
    first = annotate_click(image, 200, 200, 1, scale=scale)
    second = annotate_click(image, 200, 200, 2, scale=scale)
    assert image.getbbox() == (0, 0, 400, 400)
    assert image.getextrema() == ((100, 100),) * 3
    assert first.size == image.size
    assert first.getpixel((200, 200)) == (100, 100, 100)
    r, g, b = first.getpixel((200 - 18 * scale, 200))
    assert r > 210 and g < 75 and b < 90
    left, top, right, bottom = ImageChops.difference(first, second).getbbox()
    assert left > 200 and bottom < 200
    assert first.crop((left, top, right, bottom)).getchannel("G").getextrema()[1] > 220


@pytest.mark.parametrize("xy", [(0, 0), (199, 0), (0, 149), (199, 149)])
def test_edge_badge_keeps_number_visible(xy):
    image = Image.new("RGB", (200, 150), "black")
    a = annotate_click(image, *xy, 123)
    b = annotate_click(image, *xy, 456)
    x1, y1, x2, y2 = ImageChops.difference(a, b).getbbox()
    assert 0 < x1 < x2 < 200 and 0 < y1 < y2 < 150
