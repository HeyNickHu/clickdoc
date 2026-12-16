"""The macOS distribution policy is testable without certificates or network access."""

import importlib.util
import subprocess
from pathlib import Path

import pytest


def load_script(name):
    path = Path(__file__).resolve().parents[1] / "packaging/macos" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


local = load_script("local_sign")
release = load_script("release")
TEAM = "ABC1234567"


def test_local_signer_never_rotates_silently(monkeypatch, tmp_path):
    monkeypatch.setattr(local, "INSTALLED", tmp_path)
    monkeypatch.setattr(local, "bundle_id", lambda path: local.BUNDLE_ID)
    monkeypatch.setattr(local, "fingerprint", lambda: None)
    with pytest.raises(SystemExit, match="原证书"):
        local.initialize()
    with pytest.raises(SystemExit, match="固定签名"):
        local.check_previous(None)


def test_one_app_name_preserves_local_identity(monkeypatch, tmp_path):
    assert local.INSTALLED.name == local.BUILT.name == release.APP.name == "ClickDoc.app"
    assert local.CERT_NAME == "clickdoc Local Code Signing"
    assert local.BUNDLE_ID == "io.github.heynickhu.clickdoc.local"
    monkeypatch.setattr(local, "INSTALLED", tmp_path)
    monkeypatch.setattr(local, "bundle_id", lambda path: release.APP_ID)
    with pytest.raises(SystemExit, match="其他签名渠道"):
        local.check_previous("A" * 40)


def test_legacy_installation_still_checks_signing_identity(monkeypatch, tmp_path):
    (tmp_path / "clickdoc.app").mkdir()
    monkeypatch.setattr(local, "INSTALLED", tmp_path / "ClickDoc.app")
    monkeypatch.setattr(local, "bundle_id", lambda path: release.APP_ID)
    with pytest.raises(SystemExit, match="其他签名渠道"):
        local.check_previous("A" * 40)


def test_only_developer_id_from_same_team():
    listing = f'1) {"A" * 40} "Developer ID Application: Example ({TEAM})"\n'
    listing += f'2) {"B" * 40} "Apple Development: Example ({TEAM})"\n'
    assert release.select_identity(TEAM, listing) == "A" * 40
    with pytest.raises(SystemExit):
        release.select_identity("XYZ1234567", listing)
    listing += f'3) {"C" * 40} "Developer ID Application: Example ({TEAM})"\n'
    with pytest.raises(SystemExit):
        release.select_identity(TEAM, listing)
    assert release.select_identity(TEAM, listing, "c" * 40) == "C" * 40
    assert 'H"' not in release.public_requirement(TEAM)


def test_require_previous_public_app(monkeypatch, tmp_path):
    monkeypatch.delenv("CLICKDOC_PREVIOUS_APP", raising=False)
    monkeypatch.delenv("CLICKDOC_FIRST_RELEASE", raising=False)
    with pytest.raises(SystemExit):
        release.previous_app()
    monkeypatch.setenv("CLICKDOC_FIRST_RELEASE", "1")
    assert release.previous_app() is None
    monkeypatch.setenv("CLICKDOC_PREVIOUS_APP", str(tmp_path))
    with pytest.raises(SystemExit):
        release.previous_app()
    monkeypatch.delenv("CLICKDOC_FIRST_RELEASE")
    assert release.previous_app() == tmp_path.resolve()


def test_reject_pinned_public_identity(monkeypatch):
    monkeypatch.setattr(release, "verify", lambda *args: None)
    info = (
        "flags=0x10000(runtime)\nTimestamp=now\n# designated => "
        + release.public_requirement(TEAM)
    )
    monkeypatch.setattr(release, "output", lambda *args: info)
    assert release.designated(release.APP, TEAM) == release.public_requirement(TEAM)
    info += ' and certificate leaf = H"' + "a" * 40 + '"'
    with pytest.raises(SystemExit):
        release.designated(release.APP, TEAM)


def test_verify_in_both_directions(monkeypatch, tmp_path):
    calls = []

    def verify(app, rule):
        calls.append((app, rule))
        if app == tmp_path:
            raise subprocess.CalledProcessError(3, "codesign")

    monkeypatch.setattr(
        release, "designated", lambda app, team: "new" if app == release.APP else "old"
    )
    monkeypatch.setattr(release, "verify", verify)
    with pytest.raises(subprocess.CalledProcessError):
        release.check_upgrade(tmp_path, TEAM)
    assert calls == [(release.APP, "old"), (tmp_path, "new")]


@pytest.mark.parametrize("status", ["Invalid", "In Progress", "Rejected"])
def test_notarization_must_succeed_before_stapling(monkeypatch, status):
    monkeypatch.setattr(release, "output", lambda *args: '{"status":"' + status + '"}')
    monkeypatch.setattr(release, "run", lambda *args: pytest.fail("unexpected stapling"))
    with pytest.raises(SystemExit, match="公证未通过"):
        release.notarize("app.zip", "app", "profile")
