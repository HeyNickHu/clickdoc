"""Validate editable documents for both temporary sessions and local projects."""

import math
from dataclasses import replace

from PIL import Image

from .editing import parse_edits
from .exporter import Step
from .publication import NOTICES, Publication, text
from .recorder import Capture, View

Sources = list[Capture] | dict[str, Capture]


def step_limit(captures: Sources) -> int:
    return 10000 if isinstance(captures, dict) else len(captures)


def _field(obj, key):
    if not isinstance(obj, dict) or not isinstance(obj.get(key), str):
        raise TypeError("缺少文本字段")
    value = obj[key]
    value.encode("utf-8")
    return value


def _step(item, captures: Sources) -> Step:
    idx = item.get("id") if isinstance(item, dict) else None
    if type(idx) is not int or not 0 <= idx < 2**53:
        raise ValueError("步骤无效")
    chapter = text(item, "chapter")
    notice = text(item, "notice")
    notice_text = text(item, "noticeText", 4000)
    if notice and notice not in NOTICES:
        raise ValueError("提示类型无效")
    if isinstance(captures, dict):
        if item.get("kind") == "text":
            if "asset" in item or item.get("edits", {}).get("marks"):
                raise ValueError("纯文字步骤不能包含图片")
            return Step(
                None,
                _field(item, "title"),
                _field(item, "description"),
                chapter=chapter,
                notice=notice,
                notice_text=notice_text,
            )
        key = _field(item, "asset")
        if key not in captures:
            raise ValueError("原图不存在")
        capture = captures[key]
    else:
        if idx >= len(captures):
            raise ValueError("步骤无效")
        capture = captures[idx]
    with Image.open(capture.raw) as image:
        width, height = image.size
    edits = parse_edits(item.get("edits", {}), (width, height))
    point = item.get("point", [capture.x, capture.y])
    if (
        not isinstance(point, list)
        or len(point) != 2
        or not all(type(v) in (int, float) and math.isfinite(v) for v in point)
    ):
        raise ValueError("点击位置无效")
    x, y = point
    left, top, right, bottom = edits.crop or (0, 0, width, height)
    if not (left <= x < right and top <= y < bottom):
        raise ValueError("点击位置超出裁剪范围")
    window = _field(item, "window") if "window" in item else capture.window_name
    return Step(
        replace(capture, edits=edits, x=x, y=y, window_name=window),
        _field(item, "title"),
        _field(item, "description"),
        View(item.get("view", "full")),
        chapter,
        notice,
        notice_text,
    )


def _parse(data: dict, captures: Sources) -> tuple[str, list[Step]]:
    title = _field(data, "title")
    if data.get("steps") == []:
        raise ValueError("请先添加步骤再导出")
    if not isinstance(data.get("steps"), list) or not 1 <= len(data["steps"]) <= step_limit(
        captures
    ):
        raise ValueError("步骤数量无效")
    steps = []
    seen = set()
    for item in data["steps"]:
        step = _step(item, captures)
        if item["id"] in seen:
            raise ValueError("重复步骤")
        seen.add(item["id"])
        steps.append(step)
    return title, steps


def _validate_draft(data: dict, captures: Sources):
    """A restored document also needs editor fields omitted by older export clients."""
    doc = data.get("doc")
    if isinstance(doc, dict):
        Publication.parse(doc.get("publication", {}))
    revision = data.get("revision")
    active = data.get("active")
    if type(revision) is not int or not 1 <= revision < 2**53:
        raise ValueError("草稿版本无效")
    # Empty drafts can be saved and reopened, but exports still require content.
    if isinstance(doc, dict) and doc.get("steps") == [] and "active" in data and active is None:
        _field(doc, "title")
        return
    _parse(doc, captures)
    if type(active) is not int or not any(s["id"] == active for s in doc["steps"]):
        raise ValueError("当前步骤无效")
    for step in doc["steps"]:
        if step.get("kind") == "text":
            if step.get("edits") != {"ring": 0, "marks": [], "crop": None}:
                raise ValueError("纯文字步骤数据无效")
            continue
        if not {"window", "view", "point", "edits"} <= step.keys():
            raise ValueError("草稿字段不完整")
        if not {"marks", "ring"} <= step["edits"].keys():
            raise ValueError("编辑数据不完整")
        seen = set()
        for mark in step["edits"]["marks"]:
            number = mark.get("listNo")
            if type(number) is not int or not 1 <= number <= 10**9:
                raise ValueError("标注编号无效")
            key = mark["kind"], number
            if key in seen:
                raise ValueError("标注编号重复")
            seen.add(key)
