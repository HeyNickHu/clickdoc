import pytest
from PIL import Image

from clickdoc.recorder import Capture


@pytest.fixture
def captures(tmp_path):
    result = []
    for i, color in enumerate(["red", "green", "blue"]):
        path = tmp_path / f"_raw_{i}.png"
        Image.new("RGB", (320, 180), color).save(path)
        result.append(Capture(path, 140, 90, 1, f"窗口 <{i}> & 测试"))
    return result


@pytest.fixture(autouse=True)
def private_library(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("CLICKDOC_HOME", str(tmp_path_factory.mktemp("library")))
