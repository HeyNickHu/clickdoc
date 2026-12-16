"""Read package and macOS build versions from pyproject.toml before staging files."""

import argparse
import re
from importlib.metadata import version
from pathlib import Path


def validate(number, build, tag=None, *, stable=False):
    part = r"(?:0|[1-9][0-9]*)"
    match = re.fullmatch(rf"({part}\.{part}\.{part})(rc[1-9][0-9]*)?", number)
    if not match or type(build) is not int or build < 1:
        raise ValueError("Expected X.Y.Z or X.Y.ZrcN and a positive integer build")
    if tag is not None and tag != "v" + number:
        raise ValueError("Git tag does not match pyproject.toml")
    if stable and match[2]:
        raise ValueError("Release candidates cannot be published as stable builds")
    return number, match[1], str(build)


def project_version(tag=None, stable=False):
    import tomllib  # Packaging tools run on Python 3.11+.

    with Path(__file__).resolve().parents[1].joinpath("pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)
    number = project["project"]["version"]
    if version("clickdoc") != number:
        raise SystemExit("Installed version is stale. Reinstall the project before building.")
    return validate(number, project["tool"]["clickdoc"]["build"], tag, stable=stable)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag")
    parser.add_argument("--stable", action="store_true")
    args = parser.parse_args()
    print(project_version(args.tag, args.stable)[0])
