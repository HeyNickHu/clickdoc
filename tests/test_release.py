"""Portable release checks without running GitHub Actions or invoking Apple."""

from pathlib import Path
from runpy import run_path

import pytest

ROOT = Path(__file__).resolve().parents[1]
validate = run_path(str(ROOT / "packaging/version.py"))["validate"]


def test_version_tag_and_stable_gate():
    assert validate("0.5.0rc8", 5008, "v0.5.0rc8") == ("0.5.0rc8", "0.5.0", "5008")
    assert validate("1.2.0", 12345, "v1.2.0", stable=True)[1] == "1.2.0"
    with pytest.raises(ValueError, match="stable"):
        validate("0.5.0rc8", 5008, stable=True)
    with pytest.raises(ValueError, match="tag"):
        validate("0.5.0rc8", 5008, "v0.5.0")


@pytest.mark.parametrize("number,build", [("1.2", 1), ("1.2.3rc0", 1), ("1.2.3", -1)])
def test_invalid_version(number, build):
    with pytest.raises(ValueError):
        validate(number, build)


@pytest.mark.parametrize(
    "name,content",
    [
        ("docs/untitled.png", b""),
        ("dist-info/direct_url.json", b""),
        ("test.clickdoc", b""),
        ("signing.key", b""),
        ("module.py", b"ghp_" + b"a" * 40),
        ("metadata", b"/" + b"Users" + b"/demo/project"),
        ("../extra", b""),
    ],
)
def test_private_files_do_not_ship(name, content):
    check = run_path(str(ROOT / "packaging/audit.py"))["check"]
    assert check(name, content)
    assert not check("docs/editor.png", b"example")


@pytest.mark.parametrize("library", ["PIL/_imagingtk.so", "pypdfium2_raw/libpdfium.dylib"])
def test_native_libraries_must_not_ship_debug_paths(library):
    check = run_path(str(ROOT / "packaging/audit.py"))["check"]
    name = "Contents/Frameworks/" + library
    for user in (b"runner", b"upstream"):
        debug_path = b"/" + b"Users/" + user + b"/work/project/src/"
        assert check(name, b"\x00" + debug_path, app=True) == "user directory"
    assert not check(name, b"\x00/usr/lib/libSystem.B.dylib", app=True)


@pytest.mark.parametrize(
    ("channel", "folder"),
    [
        ("community", "community"),
        ("local", "local"),
        ("adhoc", "bundle"),
        ("release", "release"),
    ],
)
def test_dmg_builds_are_isolated(monkeypatch, channel, folder):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("CLICKDOC_BUILD_MODE", channel)
    layout = run_path(str(ROOT / "packaging/macos/dmg.py"))
    assert layout["files"] == [str(ROOT / "build" / folder / "ClickDoc.app")]
    links = {} if channel == "local" else {"Applications": "/Applications"}
    assert layout["symlinks"] == links
