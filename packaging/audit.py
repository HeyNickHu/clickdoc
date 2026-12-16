"""Check tracked/candidate sources and actual artifacts without printing matched data."""

import argparse
import re
import subprocess
import tarfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MEDIA = {
    "src/clickdoc/reviewer/app.png",
    "docs/editor.png",
    "docs/mac-install.png",
    "docs/mac-permissions.png",
    "docs/editor-dark.png",
    "docs/pdf-preview.png",
    "docs/walkthrough.gif",
    "docs/clickdoc-demo.mp4",
    "docs/social-preview.png",
}
BLOCKED = {
    ".key",
    ".pem",
    ".pfx",
    ".p12",
    ".p8",
    ".cer",
    ".mobileprovision",
    ".keychain",
    ".keychain-db",
    ".clickdoc",
    ".dmg",
    ".zip",
    ".pdf",
    ".sqlite",
    ".log",
    ".env",
}
PRIVATE = re.compile(
    rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{32,}"
    rb"|github_pat_[A-Za-z0-9_]{60,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{32,}"
)
HOME = re.compile(rb"(?:/(?:Users|home)/[^/\s]+/|[A-Za-z]:\\Users\\[^\\\s]+\\)")


def check(name, data, *, app=False):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name:
        return "unsafe archive path"
    if (
        (
            path.suffix.lower() in BLOCKED
            and not (app and name == "Contents/Resources/base_library.zip")
        )
        or path.name.startswith(".env")
        or path.name in {"direct_url.json", "guide.html", "project.json", ".DS_Store"}
        or ".clickdoc" in path.parts
    ):
        return "private or generated file"
    if (
        not app
        and path.suffix.lower()
        in {
            ".png",
            ".jpg",
            ".jpeg",
            ".webp",
            ".gif",
            ".mov",
            ".mp4",
        }
        and name not in MEDIA
        and name != "clickdoc/reviewer/app.png"
    ):
        return "unreviewed media"
    if PRIVATE.search(data):
        return "possible credential"
    # Prebuilt third-party Mach-O libraries may contain upstream CI/debug paths.
    # Still reject this builder's home directory anywhere in the application.
    vendor = (
        app and name.startswith("Contents/Frameworks/") and path.suffix in {".so", ".dylib"}
    )
    if (not vendor and HOME.search(data)) or str(Path.home()).encode() + b"/" in data:
        return "user directory"
    return None


def entries(target):
    if target == "sources":
        names = subprocess.check_output(
            ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT
        ).decode()
        for name in sorted(set(names.split("\0")) - {""}):
            path = ROOT / name
            if path.is_symlink():
                raise ValueError(f"Unexpected source link {name}")
            if path.is_file():
                yield name, path.read_bytes()
        return
    file = Path(target)
    if file.suffix == ".app":
        for path in file.rglob("*"):
            if path.is_symlink():
                if not path.resolve(strict=True).is_relative_to(file.resolve()):
                    raise ValueError("External app symlink")
            elif path.is_file():
                name = path.relative_to(file).as_posix()
                if name == "Contents/Resources/base_library.zip":
                    with ZipFile(path) as archive:
                        for member in archive.namelist():
                            yield member, archive.read(member)
                yield name, path.read_bytes()
    elif file.name.endswith(".tar.gz"):
        with tarfile.open(file, "r:gz") as archive:
            for item in archive:
                if item.isdir():
                    continue
                if not item.isfile() or not item.name.startswith(file.name[:-7] + "/"):
                    raise ValueError("Unexpected source archive entry")
                yield item.name.split("/", 1)[1], archive.extractfile(item).read()
    elif file.suffix == ".whl":
        with ZipFile(file) as archive:
            for name in archive.namelist():
                yield name, archive.read(name)
    else:
        raise ValueError("Expected sources, .app, .tar.gz or .whl")


def audit(target):
    names = set()
    app = target.endswith(".app")
    for name, data in entries(target):
        problem = check(name, data, app=app)
        if problem or name in names:
            raise SystemExit(f"{name} · {problem or 'duplicate entry'}")
        names.add(name)
    if not any(
        s.endswith(("clickdoc/reviewer/index.html", "/reviewer/index.html")) for s in names
    ):
        raise SystemExit("Missing editor assets")
    print(f"{Path(target).name} · {len(names)} files checked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="+")
    for target in parser.parse_args().targets:
        audit(target)
