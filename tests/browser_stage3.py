"""Exercise interactive recording setup, preview options, export checks and migration."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

from clickdoc.projects import Library
from clickdoc.recorder import Capture
from clickdoc.reviewer.library import LibraryServer
from clickdoc.window import Window


def exercise(page, server, root, pid):
    page.set_default_timeout(5500)
    get = page.locator
    page.goto(server.url)
    get("#record").click()
    target = Window(3, 3, "Test", "窗口 A", 0, 0, 640, 400)
    with (
        patch("clickdoc.sources.prepare_desktop"),
        patch("clickdoc.sources.visible_windows", return_value=[target]),
        patch(
            "clickdoc.sources.screens",
            return_value=[Window(-1, 0, "显示器 1", "", -640, 0, 640, 400)],
        ),
        patch("clickdoc.sources.open_screen"),
        patch(
            "clickdoc.sources.read_window",
            return_value=(target, lambda: Image.open(root / "example.png")),
        ),
    ):
        expect(get("#autoTitle")).not_to_be_checked()
        page.route("**/sources", lambda route: route.abort(), times=1)
        get("button[data-mode=window]").click()
        expect(get(".targets button")).to_contain_text("窗口 A")
        get(".targets img").evaluate("i=>i.decode()")
        get("button[data-mode=screen]").click()
        expect(get(".targets button")).to_contain_text("显示器 1")
        get(".targets img").evaluate("i=>i.decode()")
        get("button[data-mode=region]").click()
        expect(get(".areaBox img")).to_be_visible()
        get(".areaBox img").evaluate("i=>i.decode()")

        def drag(x, y, u, v):
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(u, v, steps=5)
            page.mouse.up()

        area = get(".areaBox").bounding_box()
        drag(area["x"] + 20, area["y"] + 30, area["x"] + 220, area["y"] + 130)
        expect(get(".sourceHint")).to_contain_text("区域内跨应用录制")
        if os.environ.get("CLICKDOC_SHOTS"):
            get("#sourcePicker").screenshot(path=os.environ["CLICKDOC_SHOTS"] + "/sources.png")
        get("#sourcePicker [type=submit]").click()
        assert server.pending.wait(3)
        assert server.job.target.id == -1 and server.job.target.left < 0
        server.job.state = {"elapsed": "00:08", "count": 3, "paused": False, "message": "测试"}
        expect(get("dialog strong")).to_contain_text("00:08")
        get("dialog[open] button").first.click()
        assert server.job.controls.get(timeout=3) == "pause"
        server.job.state = {**server.job.state, "finishing": True, "message": "正在保存步骤"}
        expect(get("dialog[open] h2")).to_have_text("正在结束录制")
        expect(get("dialog[open] button").last).to_be_disabled()
        server.job.state = {"done": True}
        expect(get("dialog[open]")).to_have_count(0)
        previous = server.job
        server.pending.clear()
        get("#record").click()
        get("#sourcePicker [type=submit]").click()
        assert server.pending.wait(3) and server.job is not previous
        get("dialog[open] button").last.click()
        assert server.job.stop.wait(3)
        server.job.state = {"done": True}
        expect(get("dialog[open]")).to_have_count(0)
    get("article a").first.click()
    expect(get("#picture")).to_be_visible()
    expect(get("[data-tool=lens]")).to_have_count(0)
    expect(get("#draftStatus")).to_have_text("已保存到本地")
    get("#save").click()
    expect(get("#checks summary")).to_contain_text("提醒")
    get("#checks summary").click()
    expect(get("#checks button")).to_have_count(3)
    get("#checks button").nth(1).click()
    expect(get("#name")).to_be_focused()
    get("#name").fill("第二步")
    get("#designToggle").click()
    get("[data-doc=coverTitle]").fill("第一期 · 示例")
    get("[data-doc=align]").select_option("center")
    get("#coverColor").fill("#113355")
    expect(get("#studio")).to_be_visible()
    expect(get("#proof")).to_be_hidden()
    get("#preview").click()
    expect(get("#html header h1")).to_have_text("第一期 · 示例")
    expect(get("#html header")).to_have_css("background-color", "rgb(17, 51, 85)")
    expect(get("#html header")).to_have_css("text-align", "center")
    expect(get("#draftStatus")).to_have_text("已保存到本地")
    get("#home").click()
    get(".more").click()
    get(".backup").click()
    expect(get("#projectDialog p")).to_contain_text("未打码")
    with page.expect_download() as download:
        get("#projectDialog [type=submit]").click()
    package = root / "demo.clickdoc"
    download.value.save_as(package)
    get("#package").set_input_files(package)
    expect(get("#picture")).to_be_visible()
    assert len(server.library.summaries()) == 2
    expect(get("#name")).to_have_value("第二步")
    get(".item").first.click()
    expect(get("[data-tool=lens]")).to_have_count(0)
    get("#designToggle").click()
    expect(get("[data-doc=coverTitle]")).to_have_value("第一期 · 示例")


def run(root, browser):
    raw = root / "example.png"
    image = Image.new("RGB", (640, 400), "#e0eeec")
    ImageDraw.Draw(image).ellipse((116, 85, 150, 125), fill="#11614c")
    image.save(raw)
    library = Library(root / "library")
    pid = library.create("测试项目", [Capture(raw, 42, 38, 1, "Example")] * 2)
    page = browser.new_page(viewport={"width": 1440, "height": 980})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    with LibraryServer(library) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            exercise(page, server, root, pid)
            assert not errors, errors
        except Exception:
            print(errors)
            if os.environ.get("CLICKDOC_SHOTS"):
                page.screenshot(path=os.environ["CLICKDOC_SHOTS"] + "/stage3-failure.png")
            raise
        finally:
            server.shutdown()
            library.close()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CLICKDOC_CHROMIUM"))
        try:
            run(Path(tmp), browser)
            print(
                "Recording setup, preview options, preflight, cover and project migration passed."
            )
        finally:
            browser.close()
