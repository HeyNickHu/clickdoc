"""Replace only files owned by the last export of this project."""

import hashlib
import shutil
from contextlib import contextmanager
from pathlib import Path
from tempfile import mkdtemp

from .exporter import OUTPUT_NAMES, export_guide
from .publication import FORMATS


def _digest(path):
    if path.is_symlink() or not path.is_file():
        raise FileExistsError("目录包含未由本项目生成的文件，请另存一份")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024**2), b""):
            digest.update(data)
    return digest.hexdigest()


def receipt(folder, names):
    result = {}
    for name in names:
        path = folder / name
        if name == "assets":
            if path.is_symlink() or not path.is_dir():
                raise FileExistsError("图片目录已更改，请另存一份")
            result[name] = {p.name: _digest(p) for p in path.iterdir()}
        else:
            result[name] = _digest(path)
    return result


def verify(project, folder):
    previous = project.get("receipt")
    if not previous or Path(project["output"]) != folder:
        raise FileExistsError("只能覆盖本项目上次导出的文档，请另存一份")
    names = {n for n in OUTPUT_NAMES if (folder / n).exists() or (folder / n).is_symlink()}
    if names != previous.keys() or receipt(folder, names) != previous:
        raise FileExistsError("上次导出的内容已更改或含有其他文件，请另存一份")


@contextmanager
def publish(project, folder, title, steps, settings, progress, overwrite):
    names = [FORMATS[f] for f in settings.formats]
    if "markdown" in settings.formats:
        names.append("assets")
    if not overwrite:
        export_guide(folder, title, steps, settings, progress=progress)
        yield receipt(folder, names)
        return

    verify(project, folder)
    work = Path(mkdtemp(prefix=".clickdoc-replace-", dir=folder))
    stage = work / "new"
    old = work / "old"
    old.mkdir()
    moved = []
    installed = []
    cleanup = True
    try:
        export_guide(stage, title, steps, settings, progress=progress)
        signatures = receipt(stage, names)
        verify(project, folder)
        try:
            for name in names:
                if name in project["receipt"]:
                    (folder / name).rename(old / name)
                    moved.append(name)
                (stage / name).rename(folder / name)
                installed.append(name)
            yield {**project["receipt"], **signatures}
        except BaseException:
            # Keep the backup for manual recovery if the filesystem itself fails.
            cleanup = False
            for name in reversed(installed):
                (folder / name).rename(stage / name)
            for name in moved:
                (old / name).rename(folder / name)
            cleanup = True
            raise
    finally:
        if cleanup:
            shutil.rmtree(work, ignore_errors=True)
