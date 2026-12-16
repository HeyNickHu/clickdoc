"""Validate the public macOS identity and stage only notarized GitHub release files."""

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

APP_ID = "io.github.heynickhu.clickdoc"
ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "build/release/ClickDoc.app"
CODESIGN = "/usr/bin/codesign"
XCRUN = "/usr/bin/xcrun"


def output(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT)


def run(*args):
    subprocess.run(args, check=True)


def select_identity(team, listing, selector=""):
    # The fingerprint selects a signing key for this build only. The public
    # designated requirement must keep working after certificate renewal.
    identities = re.findall(
        rf'\b([0-9A-Fa-f]{{40}}) "Developer ID Application: [^"\n]+ \({team}\)"',
        listing,
    )
    matches = {i.upper() for i in identities if not selector or i.upper() == selector.upper()}
    if len(matches) != 1:
        raise SystemExit(
            "需要唯一有效的 Developer ID Application 证书。多张时请指定 CLICKDOC_DEVELOPER_ID_SHA1。"
        )
    return matches.pop()


def previous_app():
    path = os.getenv("CLICKDOC_PREVIOUS_APP")
    first = os.getenv("CLICKDOC_FIRST_RELEASE") == "1"
    if bool(path) == first:
        raise SystemExit(
            "请指定 CLICKDOC_PREVIOUS_APP。仅首次正式签名发行可单独设置 CLICKDOC_FIRST_RELEASE=1。"
        )
    if not path:
        return None
    previous = Path(path).expanduser().resolve()
    if not previous.is_dir() or previous.is_relative_to(APP.parent):
        raise SystemExit("上一版应用必须存在且位于 build/release 之外。")
    return previous


def verify(app, requirement):
    run(
        CODESIGN,
        "--verify",
        "--deep",
        "--strict",
        "--all-architectures",
        "-R=" + requirement,
        app,
    )


def public_requirement(team):
    return (
        f'identifier "{APP_ID}" and anchor apple generic'
        " and certificate 1[field.1.2.840.113635.100.6.2.6] exists"
        " and certificate leaf[field.1.2.840.113635.100.6.1.13] exists"
        f' and certificate leaf[subject.OU] = "{team}"'
    )


def designated(app, team):
    verify(app, public_requirement(team))
    info = output(CODESIGN, "-d", "--verbose=4", "-r-", app)
    match = re.search(r"^(?:# )?designated => (.+)$", info, re.MULTILINE)
    if not match or "(runtime)" not in info or "\nTimestamp=" not in info:
        raise SystemExit(f"{app} 缺少指定要求、强化运行时或安全时间戳。")
    rule = match.group(1)
    if (
        not all(
            part in rule
            for part in (f'identifier "{APP_ID}"', "anchor apple generic", "subject.OU", team)
        )
        or 'H"' in rule
        or "cdhash" in rule
    ):
        raise SystemExit(f"{app} 的签名要求不适合跨版本升级。")
    return rule


def check_upgrade(previous, team):
    new_rule = designated(APP, team)
    if previous:
        old_rule = designated(previous, team)
        verify(APP, old_rule)
        verify(previous, new_rule)


def notarize(archive, target, profile):
    response = json.loads(
        output(
            XCRUN,
            "notarytool",
            "submit",
            archive,
            "--keychain-profile",
            profile,
            "--wait",
            "--output-format",
            "json",
        )
    )
    if response.get("status") != "Accepted":
        raise SystemExit(f"公证未通过，请查看 notarytool 日志。提交 ID {response.get('id')}")
    for action in ("staple", "validate"):
        run(XCRUN, "stapler", action, target)


def package(identity, profile):
    name = f"clickdoc-{version('clickdoc')}-macos-{platform.machine()}"
    destination = ROOT / "dist/release" / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise SystemExit(f"已存在同版本发布目录 {destination}，未覆盖。")
    with TemporaryDirectory(dir=destination.parent) as tmp:
        work = Path(tmp)
        archive = work / "clickdoc.zip"
        run("/usr/bin/ditto", "-c", "-k", "--keepParent", APP, archive)
        notarize(archive, APP, profile)
        run("/usr/sbin/spctl", "--assess", "--type", "execute", APP)
        staged = work / "validated"
        staged.mkdir()
        dmg = staged / (name + ".dmg")
        os.environ["CLICKDOC_BUILD_MODE"] = "release"
        run(sys.executable, "-m", "dmgbuild", "-s", "packaging/macos/dmg.py", "ClickDoc", dmg)
        run(CODESIGN, "--force", "--timestamp", "--sign", identity, dmg)
        notarize(dmg, dmg, profile)
        run("/usr/bin/hdiutil", "verify", dmg)
        run(
            "/usr/sbin/spctl",
            "--assess",
            "--type",
            "open",
            "--context",
            "context:primary-signature",
            dmg,
        )
        digest = hashlib.sha256(dmg.read_bytes()).hexdigest()
        dmg.with_suffix(".dmg.sha256").write_text(f"{digest}  {dmg.name}\n", encoding="ascii")
        staged.rename(destination)
    print(f"公证及校验通过，待发布文件在 {destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["identity", "verify", "package"])
    args = parser.parse_args()
    os.chdir(ROOT)
    team = os.getenv("CLICKDOC_TEAM_ID", "")
    profile = os.getenv("CLICKDOC_NOTARY_PROFILE", "")
    if not re.fullmatch(r"[A-Z0-9]{10}", team) or not profile.strip():
        raise SystemExit("公开构建需要 CLICKDOC_TEAM_ID 和 CLICKDOC_NOTARY_PROFILE，已停止。")
    previous = previous_app()
    identity = select_identity(
        team,
        output("/usr/bin/security", "find-identity", "-v", "-p", "codesigning"),
        os.getenv("CLICKDOC_DEVELOPER_ID_SHA1", ""),
    )
    if args.action == "identity":
        if previous:
            designated(previous, team)
        print(identity)
        return
    check_upgrade(previous, team)
    if args.action == "package":
        package(identity, profile)


if __name__ == "__main__":
    main()
