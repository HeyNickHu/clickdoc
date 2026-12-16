import sys
from types import SimpleNamespace

import pytest
from PIL import Image
from typer.testing import CliRunner

from clickdoc import cli
from clickdoc.recorder import Capture
from clickdoc.window import Window


def test_version_uses_product_name():
    result = CliRunner().invoke(cli.app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"ClickDoc {cli.version('clickdoc')}"


@pytest.mark.parametrize("temporary", [True, False])
def test_no_review_and_cleanup(monkeypatch, tmp_path, temporary):
    target = Window(9, 1, "App", "Demo", 0, 0, 250, 150)
    monkeypatch.setattr(cli, "prepare_desktop", lambda: None)
    monkeypatch.setattr(cli, "active_window", lambda: target)
    monkeypatch.setattr(cli.time, "sleep", lambda n: None)
    monkeypatch.setitem(sys.modules, "pynput", SimpleNamespace(mouse=object()))

    def run(self, report):
        assert self.debounce == 0.25
        raw = self.directory / "_raw_01.png"
        Image.new("RGB", (250, 150), "gray").save(raw)
        self.captures.append(Capture(raw, 100, 70, 1, "Demo"))

    monkeypatch.setattr(cli.Recorder, "run", run)
    result = CliRunner().invoke(
        cli.app,
        [
            "record",
            *(["--temporary"] if temporary else []),
            "--no-review",
            "-o",
            str(tmp_path),
            "-t",
            "演示",
            "-d",
            "0.25",
        ],
    )
    assert result.exit_code == 0, result.output
    assert (tmp_path / "README.md").read_text(encoding="utf-8").startswith("# 演示")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["README.md", "assets", "guide.html"]
    assert [p.name for p in tmp_path.rglob("*.png")] == ["step_01.png"]
    assert len(cli.Library().summaries()) == (0 if temporary else 1)


def test_invalid_debounce():
    for value in ("-1", "nan", "inf"):
        result = CliRunner().invoke(cli.app, ["record", "-d", value])
        assert result.exit_code == 2, result.output


def test_v02_options(monkeypatch, tmp_path):
    target = Window(9, 1, "App", "Demo", 0, 0, 1200, 800)
    monkeypatch.setattr(cli, "prepare_desktop", lambda: None)
    monkeypatch.setattr(cli, "active_window", lambda: target)
    monkeypatch.setattr(cli.time, "sleep", lambda n: None)
    monkeypatch.setitem(sys.modules, "pynput", SimpleNamespace(mouse=object()))

    def run(self, report):
        assert not self.pre_click and not self.dedup and self.region
        assert self.bindings["stop"] == "ctrl+shift+q"
        raw = self.directory / "_raw_01.png"
        Image.new("RGB", (1200, 800), "white").save(raw)
        self.captures.append(Capture(raw, 550, 500, 1, "Demo"))

    monkeypatch.setattr(cli.Recorder, "run", run)
    result = CliRunner().invoke(
        cli.app,
        [
            "record",
            "-o",
            str(tmp_path),
            "--no-review",
            "--no-pre-click",
            "--no-dedup",
            "--screen-region",
            "--view",
            "both",
            "--hotkey",
            "stop=ctrl+shift+q",
        ],
    )
    assert result.exit_code == 0, result.output
    with Image.open(tmp_path / "assets/step_01_focus.png") as im:
        assert im.size == (480, 270)


def test_invalid_cli_hotkey():
    result = CliRunner().invoke(cli.app, ["record", "--hotkey", "stop=p"])
    assert result.exit_code == 2
