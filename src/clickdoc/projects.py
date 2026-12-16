"""Private, versioned projects. Only rendered documents cross the export boundary."""

import io
import json
import math
import os
import re
import secrets
import shutil
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from PIL import Image, ImageOps

from .document import _parse, _validate_draft
from .exporter import OUTPUT_NAMES
from .preferences import publication
from .publication import Publication
from .recorder import Capture, View
from .recovery import atomic_json, recover_sessions
from .reexport import publish, verify

PROJECT_ID = r"[0-9a-f]{12}"
ASSET_ID = r"[0-9a-f]{32}"


class Conflict(ValueError):
    """A different editor committed first."""


def text_step(idx=0):
    return {
        "id": idx,
        "kind": "text",
        "title": "",
        "description": "",
        "edits": {"marks": [], "ring": 0, "crop": None},
    }


def image_step(idx, key, capture, view=View.FULL, *, imported=False):
    return {
        "id": idx,
        "asset": key,
        "window": capture.window_name,
        "title": capture.suggestion,
        "description": "",
        "view": view.value,
        "point": [capture.x, capture.y],
        "edits": {"marks": [], "ring": 0 if imported else 100, "crop": None},
    }


def geometry(capture):
    with Image.open(capture.raw) as image:
        return {
            "width": image.width,
            "height": image.height,
            "scale": capture.scale,
            "point": [capture.x, capture.y],
        }


def available_output(path):
    if not any((path / n).exists() or (path / n).is_symlink() for n in OUTPUT_NAMES):
        return path
    base = re.sub(r"-\d{2,}$", "", path.name)
    index = 2
    while True:
        candidate = path.with_name(f"{base}-{index:02d}")
        if not candidate.exists():
            return candidate
        index += 1


class Library:
    def __init__(self, root: Path | None = None):
        home = root or Path(os.environ.get("CLICKDOC_HOME", "~/.clickdoc"))
        self.root = home.expanduser().resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.preferences = None
        self.projects = self.root / "projects"
        self.projects.mkdir(mode=0o700, exist_ok=True)
        self.trash = self.root / "trash"
        self.trash.mkdir(mode=0o700, exist_ok=True)
        if self.trash.is_symlink() or self.projects.is_symlink():
            raise ValueError("项目库路径无效")
        self._mutex = threading.Lock()
        # Keep detached originals available for undo only during this session.
        self.pool: dict[str, dict[str, Capture]] = {}

    @contextmanager
    def writing(self):
        """Serialize read/compare/replace across CLI processes and HTTP threads."""
        with self._mutex, (self.root / ".lock").open("a+b") as lock:
            if sys.platform == "win32":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX)
            yield  # Closing the handle releases the lock, including on process exit.

    def folder(self, pid):
        if not isinstance(pid, str) or not re.fullmatch(PROJECT_ID, pid):
            raise ValueError("项目 ID 无效")
        folder = self.projects / pid
        if folder.resolve() != folder or (folder / "originals").is_symlink():
            raise ValueError("项目路径无效")
        return folder

    def output(self, path):
        path = Path(path).expanduser().resolve()
        if path == self.root or self.root in path.parents or path in self.root.parents:
            raise ValueError("请将分享目录与本地项目库分开")
        return path

    def _manifest(self, folder, pid, name="project.json"):
        file = folder / name
        if file.is_symlink():
            raise ValueError("项目路径无效")
        if not file.is_file():
            raise FileNotFoundError("项目不存在或已删除")
        data = json.loads(file.read_text(encoding="utf-8"))
        if data["schema"] != 1 or data["id"] != pid:
            raise ValueError("不支持的项目版本")
        if not isinstance(data["draft"]["doc"]["steps"], list) or not isinstance(
            data["assets"], dict
        ):
            raise TypeError("草稿损坏")
        return data

    def _read_folder(self, folder, pid):
        try:
            return self._manifest(folder, pid)
        except (
            FileNotFoundError,
            json.JSONDecodeError,
            UnicodeDecodeError,
            KeyError,
            TypeError,
        ):
            try:
                data = self._manifest(folder, pid, "previous.json")
            except FileNotFoundError as exc:
                raise ValueError("项目不存在或已删除") from exc
            data["recovered"] = True
            data["draft"]["revision"] += 1
            return data

    def read(self, pid, revision=None):
        data = self._read_folder(self.folder(pid), pid)
        if revision is not None and revision != data["draft"]["revision"]:
            raise Conflict("项目已在其他页面更新，请刷新后再编辑")
        return data

    def _write(self, project):
        folder = self.folder(project["id"])
        path = folder / "project.json"
        if path.exists():
            previous = self.read(project["id"])
            if previous["draft"]["doc"] != project["draft"]["doc"]:
                history = folder / "previous.json"
                if history.is_file():
                    try:
                        old = self._manifest(folder, project["id"], "previous.json")
                        self.pool.setdefault(project["id"], {}).update(self.sources(old))
                    except (OSError, ValueError, TypeError, KeyError):
                        pass  # A damaged older snapshot must not block saving.
                atomic_json(history, previous)
                project.pop("recovered", None)
        project["updated"] = time.time()
        atomic_json(path, project)

    def summaries(self, deleted=False):
        if not deleted:
            recover_sessions(self)
        results = []
        for entry in (self.trash if deleted else self.projects).iterdir():
            if not re.fullmatch(PROJECT_ID, entry.name) or entry.is_symlink():
                continue
            try:
                p = self._read_folder(entry, entry.name) if deleted else self.read(entry.name)
                doc = p["draft"]["doc"]
                results.append(
                    {
                        "id": entry.name,
                        "title": doc["title"].strip() or "操作指南",
                        "count": len(doc["steps"]),
                        "updated": p["updated"],
                        "revision": p["draft"]["revision"],
                        "cover": any("asset" in s for s in doc["steps"]),
                        "exported": p["exported"],
                        "recovered": p.get("recovered", False),
                        "previous": (entry / "previous.json").is_file(),
                    }
                )
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                # One damaged manifest shouldn't prevent access to other projects.
                continue
        return sorted(results, key=lambda r: r["updated"], reverse=True)

    def sources(self, project, only=None):
        pid = project["id"]
        folder = self.folder(pid) / "originals"
        # Rendering a thumbnail must not stat every original in a long guide.
        known = self.pool.get(pid, {})
        assets = project["assets"]
        if only is not None:
            sources = {only: known[only]} if only in known else {}
            assets = {only: assets[only]} if only in assets else {}
        else:
            sources = known.copy()
        for key, info in assets.items():
            if not re.fullmatch(ASSET_ID, key):
                raise ValueError("无效的图片编号")
            raw = folder / f"{key}.png"
            if raw.is_symlink() or not raw.is_file():
                raise ValueError("项目原图丢失")
            scale = info["scale"]
            if not math.isfinite(scale) or not 0 < scale <= 32:
                raise ValueError("无效的图片比例")
            sources[key] = Capture(raw, *info["point"], scale, "")
        return sources

    def _store(self, pid, capture):
        key = secrets.token_hex(16)
        raw = self.folder(pid) / "originals" / f"{key}.png"
        try:
            shutil.copyfile(capture.raw, raw)
        except BaseException:
            raw.unlink(missing_ok=True)
            raise
        source = Capture(raw, capture.x, capture.y, capture.scale, capture.window_name)
        self.pool.setdefault(pid, {})[key] = source
        return key

    def import_image(self, pid, body):
        # Re-encode pixels, discard EXIF / text chunks and never trust a supplied filename.
        try:
            with Image.open(io.BytesIO(body), formats=("PNG", "JPEG", "WEBP")) as src:
                if src.width * src.height > 40_000_000 or max(src.size) > 32768:
                    raise ValueError("图片尺寸过大，请使用 4000 万像素以内的图片")
                rgba = ImageOps.exif_transpose(src).convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
        except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
            raise ValueError("请使用有效的 PNG、JPEG 或 WebP 图片") from exc
        with self.writing():
            self.read(pid)
            key = secrets.token_hex(16)
            raw = self.folder(pid) / "originals" / f"{key}.png"
            try:
                image.save(raw, compress_level=1)
            except BaseException:
                raw.unlink(missing_ok=True)
                raise
            cap = Capture(raw, image.width // 2, image.height // 2, 1, "")
            self.pool.setdefault(pid, {})[key] = cap
            return {"step": image_step(0, key, cap, imported=True), "geometry": geometry(cap)}

    @contextmanager
    def _new_project(self, output=None):
        pid = secrets.token_hex(6)
        output = self.output(output or "clickdoc-out")
        folder = self.folder(pid)
        with self.writing():
            folder.mkdir(mode=0o700)
            try:
                (folder / "originals").mkdir(mode=0o700)
                p = {
                    "schema": 1,
                    "id": pid,
                    "assets": {},
                    "output": str(output),
                    "exported": False,
                }
                yield p
            except BaseException:
                self.pool.pop(pid, None)
                shutil.rmtree(folder)
                raise

    def apply_defaults(self, steps, doc=None):
        if not self.preferences:
            return
        prefs = self.preferences.values
        for item in steps:
            item["edits"].update(ring=prefs["ring"], ringColor=prefs["color"])
        if doc is not None:
            doc["publication"] = publication(prefs)

    def create(self, title, captures=(), view=View.FULL, output=None):
        with self._new_project(output) as p:
            steps = [
                image_step(i, self._store(p["id"], c), c, view) for i, c in enumerate(captures)
            ]
            doc = {"title": title, "steps": steps or [text_step()]}
            self.apply_defaults(steps, doc)
            self._commit(p, {"doc": doc, "active": 0, "revision": 1})
            return p["id"]

    def duplicate(self, pid, title, revision):
        with self._new_project() as copy:
            source = self.read(pid, revision)
            draft = source["draft"]
            draft["revision"] = 1
            draft["doc"]["title"] = title.strip() or draft["doc"]["title"] + " 副本"
            originals = self.sources(source)
            # Exclude detached originals retained in memory for undo.
            keys = {}
            for step in draft["doc"]["steps"]:
                if "asset" in step:
                    key = step["asset"]
                    if key not in keys:
                        keys[key] = self._store(copy["id"], originals[key])
                    step["asset"] = keys[key]
            copy["output"] = str(self.output("clickdoc-out-" + copy["id"]))
            self._commit(copy, draft)
            return copy["id"]

    def _commit(self, p, draft):
        sources = self.sources(p)
        _validate_draft(draft, sources)
        self.pool.setdefault(p["id"], {}).update(sources)
        if p.get("draft", {}).get("doc") != draft["doc"]:
            p["exported"] = False
        p["draft"] = draft
        p["assets"] = {
            key: {"point": [sources[key].x, sources[key].y], "scale": sources[key].scale}
            for key in {s["asset"] for s in draft["doc"]["steps"] if "asset" in s}
        }
        self._write(p)

    def save(self, pid, draft, base):
        with self.writing():
            p = self.read(pid, base)
            if (
                type(base) is not int
                or type(draft.get("revision")) is not int
                or draft["revision"] <= base
            ):
                raise Conflict("草稿版本已过期")
            self._commit(p, draft)

    def insert(self, pid, captures, position, revision):
        with self.writing():
            p = self.read(pid, revision)
            draft = p["draft"]
            steps = draft["doc"]["steps"]
            if not 0 <= position <= len(steps) or not captures:
                raise ValueError("没有可插入的步骤")
            start = max((s["id"] for s in steps), default=-1) + 1
            items = [
                image_step(start + i, self._store(pid, c), c) for i, c in enumerate(captures)
            ]
            self.apply_defaults(items)
            steps[position:position] = items
            draft.update(active=start, revision=revision + 1)
            self._commit(p, draft)
            return draft

    def rename(self, pid, title, revision):
        if not title.strip():
            raise ValueError("请输入项目名称")
        with self.writing():
            p = self.read(pid, revision)
            p["draft"]["doc"]["title"] = title.strip()
            p["draft"]["revision"] += 1
            p["exported"] = False
            self._write(p)

    def delete(self, pid, revision):
        with self.writing():
            self.read(pid, revision)
            if (self.trash / pid).exists():
                raise Conflict("回收站中已存在同名项目")
            self.folder(pid).rename(self.trash / pid)
            self.pool.pop(pid, None)

    def undelete(self, pid, revision, *, purge=False):
        with self.writing():
            original = self.folder(pid)
            folder = self.trash / pid
            if folder.is_symlink() or (folder / "originals").is_symlink():
                raise ValueError("项目路径无效")
            p = self._read_folder(folder, pid)
            if p["draft"]["revision"] != revision or original.exists():
                raise Conflict("项目已变更，请刷新")
            if purge:
                shutil.rmtree(folder)
                return
            p["draft"]["revision"] += 1
            p["updated"] = time.time()
            atomic_json(folder / "project.json", p)
            folder.rename(original)

    def rollback(self, pid, revision):
        with self.writing():
            current = self.read(pid, revision)
            previous = self._manifest(self.folder(pid), pid, "previous.json")
            draft = previous["draft"]
            draft["revision"] = revision + 1
            previous_sources = self.sources(previous)
            _validate_draft(draft, previous_sources)
            self.pool.setdefault(pid, {}).update(previous_sources)
            self._commit(current, draft)

    def export_plan(self, pid, output):
        p = self.read(pid)
        dest = self.output(output)
        alternative = available_output(dest)
        if dest == alternative:
            return {}
        try:
            verify(p, dest)
        except OSError as exc:
            return {"copy": str(alternative), "reason": str(exc)}
        return {"copy": str(alternative), "replace": True}

    def export(
        self, pid, output=None, revision=None, *, progress=None, overrides=None, overwrite=False
    ):
        with self.writing():
            p = self.read(pid, revision)
            dest = self.output(
                output
                or (Path(p["output"]) if overwrite else available_output(Path(p["output"])))
            )
            title, steps = _parse(p["draft"]["doc"], self.sources(p))
            settings = Publication.parse(
                {**p["draft"]["doc"].get("publication", {}), **(overrides or {})}
            )
            with publish(p, dest, title, steps, settings, progress, overwrite) as receipt:
                p.update(output=str(dest), exported=True, receipt=receipt)
                self._write(p)
            return dest

    def close(self):
        with self.writing():
            for pid, known in self.pool.items():
                try:
                    used = set(self.read(pid)["assets"])
                    if (self.folder(pid) / "previous.json").is_file():
                        used.update(
                            self._manifest(self.folder(pid), pid, "previous.json")["assets"]
                        )
                except (OSError, ValueError, KeyError):
                    continue
                for key in known.keys() - used:
                    known[key].raw.unlink(missing_ok=True)
            self.pool.clear()
