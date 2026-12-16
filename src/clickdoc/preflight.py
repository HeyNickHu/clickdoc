"""Check only the steps in the pending export, without modifying its draft."""

import hashlib

from PIL import Image

from .document import _step, step_limit


def inspect_steps(data, sources):
    steps = data.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= step_limit(sources):
        raise ValueError("请先添加步骤")
    issues, signatures, known = [], {}, {}
    if not data.get("title", "").strip():
        issues.append({"step": 0, "message": "指南标题为空，将使用「操作指南」"})

    for n, item in enumerate(steps, 1):

        def warn(message, block=False, n=n):
            issues.append({"step": n, "message": message, "block": block})

        if not item.get("title", "").strip():
            warn(f"标题为空，将使用 Step {n}")
        try:
            capture = _step(item, sources).capture
            if not capture:
                continue
            if any(
                (m.kind == "arrow" and m.points[:2] == m.points[2:])
                or (m.kind == "brush" and len(m.points) == 2)
                for m in capture.edits.marks
            ):
                warn("有未展开的箭头或单点画笔，请检查标注")
            if capture.raw not in known:
                with Image.open(capture.raw) as image:
                    image.verify()
                digest = hashlib.sha256()
                with capture.raw.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                known[capture.raw] = digest.digest()
            first = signatures.setdefault(known[capture.raw], n)
            if first != n:
                warn(f"与第 {first} 步使用相同截图")
        except (OSError, SyntaxError, IndexError, KeyError, Image.DecompressionBombError):
            warn("截图缺失或损坏，请重新导入", True)
        except ValueError as exc:
            warn(str(exc), True)
    return issues
