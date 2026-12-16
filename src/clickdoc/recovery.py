"""Local recording journals. Only sessions without a live owner can be recovered."""

import json
import os
import secrets
import shutil
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from .recorder import View


def atomic_json(path, data):
    body = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    tmp = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as f:
            tmp = Path(f.name)
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _lock(handle):
    if sys.platform == "win32":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def recording_workspace(library, title, view=View.FULL):
    """Maintain a complete project manifest beside the last committed frame."""
    if library is None:
        with TemporaryDirectory(prefix=".clickdoc-record-") as folder:
            yield Path(folder), None
        return
    from .projects import image_step

    pid = secrets.token_hex(6)
    folder = library.projects / (pid + ".pending")
    originals = folder / "originals"
    with library.writing():
        folder.mkdir(mode=0o700)
        originals.mkdir(mode=0o700)
        owner = (folder / ".owner").open("xb")
        _lock(owner)

    def checkpoint(captures):
        if not captures:
            (folder / "project.json").unlink(missing_ok=True)
            return
        steps = [image_step(i, c.raw.stem, c, view) for i, c in enumerate(captures)]
        doc = {"title": title or "操作指南", "steps": steps}
        library.apply_defaults(steps, doc)
        atomic_json(
            folder / "project.json",
            {
                "schema": 1,
                "id": pid,
                "updated": time.time(),
                "recovered": True,
                "output": str(Path("clickdoc-out-" + pid).resolve()),
                "exported": False,
                "draft": {"doc": doc, "active": steps[-1]["id"], "revision": 1},
                "assets": {
                    c.raw.stem: {"point": [c.x, c.y], "scale": c.scale} for c in captures
                },
            },
        )

    completed = False
    try:
        yield originals, checkpoint
        completed = True
    finally:
        with library.writing():
            owner.close()
            if completed or not (folder / "project.json").exists():
                shutil.rmtree(folder)


def recover_sessions(library):
    """Promote interrupted recordings, including partial supplements, as new projects."""
    import re

    from .projects import PROJECT_ID

    with library.writing():
        for folder in library.projects.glob("*.pending"):
            if (
                not re.fullmatch(PROJECT_ID, folder.stem)
                or folder.is_symlink()
                or not folder.is_dir()
            ):
                continue
            try:
                owner = folder / ".owner"
                if owner.is_symlink():
                    continue
                with owner.open("r+b") as f:
                    _lock(f)
                if not (folder / "project.json").exists():
                    shutil.rmtree(folder)
                    continue
                destination = library.folder(folder.stem)
                if not destination.exists():
                    folder.rename(destination)
                    (destination / ".owner").unlink(missing_ok=True)
            except OSError:
                # Still recording elsewhere, or not accessible to this process.
                continue
