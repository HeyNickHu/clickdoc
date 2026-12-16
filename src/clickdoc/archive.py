"""Portable, local project backups. Archive names never become destination paths."""

import io
import json
import math
import re
import zlib
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from PIL import Image

from .projects import ASSET_ID, Library
from .recorder import Capture

LIMIT = 512 * 1024**2
MANIFEST = "project.json"


def backup(lib: Library, pid: str, revision=None) -> bytes:
    buffer = io.BytesIO()
    with lib.writing(), ZipFile(buffer, "w") as archive:
        project = lib.read(pid, revision)
        sources = lib.sources(project)
        manifest = {k: project[k] for k in ("schema", "draft", "assets")}
        raw = json.dumps(manifest, ensure_ascii=False, allow_nan=False).encode()
        if len(raw) > 8 * 1024**2:
            raise ValueError("项目清单过大，请拆分项目")
        archive.writestr(MANIFEST, raw)
        for key in project["assets"]:
            path = sources[key].raw
            if buffer.tell() + path.stat().st_size > LIMIT:
                raise ValueError("项目包超过 512 MiB，请拆分项目")
            archive.write(path, f"originals/{key}.png")
    if buffer.tell() > LIMIT:
        raise ValueError("项目包超过 512 MiB，请拆分项目")
    return buffer.getvalue()


def _image(archive, key, info, folder):
    raw = archive.read(f"originals/{key}.png")
    with Image.open(io.BytesIO(raw), formats=["PNG"]) as source:
        if source.width * source.height > 40_000_000 or max(source.size) > 32768:
            raise ValueError("原图超过 4000 万像素或单边 32768 像素")
        x, y = info["point"]
        scale = info["scale"]
        if not (
            all(type(v) in (float, int) and math.isfinite(v) for v in (x, y, scale))
            and 0 <= x < source.width
            and 0 <= y < source.height
            and 0 < scale <= 32
        ):
            raise ValueError("原图坐标或比例无效")
        clean = source.convert("RGB")
        clean.info.clear()
        path = folder / f"{key}.png"
        clean.save(path, compress_level=1)
        return Capture(path, x, y, scale, "")


def restore(lib: Library, body: bytes) -> str:
    if len(body) > LIMIT:
        raise ValueError("项目包超过 512 MiB")
    try:
        with ZipFile(io.BytesIO(body)) as archive:
            files = archive.infolist()
            if (
                len(files) > 10001
                or sum(f.file_size for f in files) > LIMIT
                or archive.getinfo(MANIFEST).file_size > 8 * 1024**2
            ):
                raise ValueError("项目包内容超出限制")
            manifest = json.loads(archive.read(MANIFEST))
            draft, assets = manifest["draft"], manifest["assets"]
            if manifest["schema"] != 1 or not isinstance(assets, dict):
                raise ValueError("不支持的项目包版本")
            expected = {MANIFEST}
            for key in assets:
                if not re.fullmatch(ASSET_ID, key):
                    raise ValueError("无效的原图编号")
                expected.add(f"originals/{key}.png")
            used = {s["asset"] for s in draft["doc"]["steps"] if "asset" in s}
            if (
                used != set(assets)
                or len(files) != len(expected)
                or set(archive.namelist()) != expected
            ):
                raise ValueError("项目包文件缺失、重复或多余")
            with lib._new_project() as project:
                pid = project["id"]
                folder = lib.folder(pid) / "originals"
                lib.pool[pid] = {
                    key: _image(archive, key, info, folder) for key, info in assets.items()
                }
                draft["revision"] = 1
                project["output"] = str(lib.output("clickdoc-out-" + pid))
                lib._commit(project, draft)
                return pid
    except (
        BadZipFile,
        EOFError,
        zlib.error,
        KeyError,
        AttributeError,
        TypeError,
        RuntimeError,
        SyntaxError,
        OSError,
        OverflowError,
        Image.DecompressionBombError,
    ) as exc:
        raise ValueError("项目包损坏或格式不受支持") from exc


def restore_file(lib: Library, path: Path) -> str:
    if path.stat().st_size > LIMIT:
        raise ValueError("项目包超过 512 MiB")
    return restore(lib, path.read_bytes())
