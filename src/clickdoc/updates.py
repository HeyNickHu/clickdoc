"""Explicit, read-only release check. Never execute remote content."""

import json
import re
from importlib.metadata import version
from urllib.error import HTTPError
from urllib.request import Request, urlopen

VERSION = version("clickdoc")
REPOSITORY = "https://github.com/HeyNickHu/clickdoc"
LINKS = {
    "github": REPOSITORY,
    "issues": REPOSITORY + "/issues/new",
    "license": REPOSITORY + "/blob/main/LICENSE",
    "releases": REPOSITORY + "/releases/latest",
}


def check_update():
    request = Request(
        "https://api.github.com/repos/HeyNickHu/clickdoc/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "clickdoc"},
    )
    try:
        with urlopen(request, timeout=6) as response:
            data = json.loads(response.read(512 * 1024))
        tag = data.get("tag_name")
        if not isinstance(tag, str) or not re.fullmatch(r"v?\d{1,6}\.\d{1,6}\.\d{1,6}", tag):
            raise ValueError
        latest = tuple(map(int, tag.lstrip("v").split(".")))
        current = tuple(map(int, VERSION.split("rc")[0].split(".")))
        newer = latest > current or (latest == current and "rc" in VERSION)
        return {"tag": tag, "newer": newer}
    except HTTPError as exc:
        if exc.code == 404:
            raise ValueError("尚未找到公开的正式版") from exc
        raise ValueError("GitHub 暂时无法访问，请稍后重试") from exc
    except (OSError, ValueError, AttributeError, RecursionError) as exc:
        raise ValueError("检查失败，请检查网络连接或稍后重试") from exc
