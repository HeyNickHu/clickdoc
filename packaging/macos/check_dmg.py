"""Verify a DMG, run a disposable install and leave any real installation alone."""

import argparse
import hashlib
import os
import plistlib
import runpy
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
APP = "ClickDoc.app"


def run(*args, **kwargs):
    subprocess.run(args, check=True, timeout=180, **kwargs)


def verify(image, mount, work, channel):
    number, short, build = runpy.run_path(str(ROOT / "packaging/version.py"))[
        "project_version"
    ]()
    suffix = {"adhoc": ".testing", "local": ".local", "release": "", "community": ""}[channel]
    expected = {
        "CFBundleName": "ClickDoc",
        "CFBundleDisplayName": "ClickDoc",
        "CFBundleExecutable": "clickdoc",
        "CFBundleIdentifier": "io.github.heynickhu.clickdoc" + suffix,
        "CFBundleVersion": build,
        "CFBundleShortVersionString": short,
    }
    if not image.name.startswith(f"clickdoc-{number}-macos-"):
        raise ValueError("Unexpected image version")
    if not (mount / ".DS_Store").is_file() or not list(mount.glob(".background.*")):
        raise ValueError("Finder layout or artwork missing")
    if channel != "local" and os.readlink(mount / "Applications") != "/Applications":
        raise ValueError("Invalid Applications shortcut")
    installed = work / "Applications" / APP
    installed.parent.mkdir()
    run("/usr/bin/ditto", mount / APP, installed)
    info = plistlib.loads((installed / "Contents/Info.plist").read_bytes())
    if not expected.items() <= info.items():
        raise ValueError("Wrong bundle channel or version")
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", installed)
    if channel in {"community", "adhoc"}:
        signature = subprocess.check_output(
            ["/usr/bin/codesign", "-dv", "--verbose=4", installed],
            stderr=subprocess.STDOUT,
            text=True,
        ).splitlines()
        if (
            "Signature=adhoc" not in signature
            or "Identifier=" + expected["CFBundleIdentifier"] not in signature
        ):
            raise ValueError("Expected ad hoc signing for this channel")
        if channel == "community":
            architecture = os.uname().machine
            if image.name != f"clickdoc-{number}-macos-{architecture}.dmg":
                raise ValueError("Unexpected community image name")
            run(
                "/usr/bin/lipo",
                installed / "Contents/MacOS/clickdoc",
                "-verify_arch",
                architecture,
            )
    elif channel == "local":
        signer = runpy.run_path(str(ROOT / "packaging/macos/local_sign.py"))
        signer["verify"](installed, signer["check_previous"](signer["fingerprint"]()))
    elif channel == "release":
        run("/usr/bin/xcrun", "stapler", "validate", installed)
        run("/usr/sbin/spctl", "--assess", "--type", "execute", installed)
    runpy.run_path(str(ROOT / "packaging/audit.py"))["audit"](str(installed))
    # The smoke suite uses its own disposable library. This second library
    # verifies that removing an app copy leaves separately stored data readable.
    from clickdoc.projects import Library

    data = work / "projects-home"
    lib = Library(data)
    pid = lib.create("Installation test")
    lib.close()
    run(
        installed / "Contents/MacOS/clickdoc",
        "--smoke-test",
        env={**os.environ, "CLICKDOC_HOME": str(data)},
    )
    shutil.rmtree(installed)
    lib = Library(data)
    try:
        if lib.read(pid)["draft"]["doc"]["title"] != "Installation test":
            raise ValueError("Project unavailable after uninstall")
    finally:
        lib.close()
    print(f"Verified installation and removal · {number} ({build}) · {channel}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument(
        "--channel", choices=["local", "adhoc", "community", "release"], required=True
    )
    args = parser.parse_args()
    image = args.image.resolve(strict=True)
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    if image.with_suffix(".dmg.sha256").read_text().split() != [digest, image.name]:
        raise SystemExit("DMG checksum mismatch")
    run("/usr/bin/hdiutil", "verify", image)
    with TemporaryDirectory() as directory:
        work = Path(directory)
        mount = work / "volume"
        run(
            "/usr/bin/hdiutil",
            "attach",
            image,
            "-readonly",
            "-nobrowse",
            "-noautoopen",
            "-mountpoint",
            mount,
        )
        try:
            verify(image, mount, work, args.channel)
        finally:
            run("/usr/bin/hdiutil", "detach", mount)


if __name__ == "__main__":
    main()
