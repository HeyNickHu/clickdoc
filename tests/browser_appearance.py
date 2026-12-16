"""Verify the app appearance separately from the guide's own theme."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from clickdoc.projects import Library
from clickdoc.recorder import Capture
from clickdoc.reviewer.library import LibraryServer


def run(root, browser):
    lib = Library(root / "private")
    page = browser.new_page(viewport={"width": 1320, "height": 840}, color_scheme="light")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    get = page.locator

    def shot(name):
        if folder := os.getenv("CLICKDOC_SHOTS"):
            page.screenshot(path=str(Path(folder) / (name + ".png")), animations="disabled")

    def select(mode):
        get("#appearanceToggle").click()
        get(f"#appearancePanel [data-mode={mode}]").click()
        expect(get("#appearancePanel")).to_be_hidden()
        expect(get("html")).to_have_attribute("data-appearance", mode)

    with LibraryServer(lib) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            page.goto(server.url)
            expect(get("#empty")).to_be_visible()
            page.emulate_media(color_scheme="dark")
            expect(get("html")).to_have_attribute("data-tone", "dark")
            shot("welcome-dark")
            select("light")
            expect(get("html")).to_have_attribute("data-tone", "light")
            shot("welcome-light")
            captures = []
            for i, selector in enumerate(
                ("#record", "#sourcePicker .recordName", "#sourcePicker [type=submit]")
            ):
                if i == 1:
                    get("#record").click()
                    get(".recordName").fill("产品操作指南")
                box = get(selector).bounding_box()
                path = root / f"example-{i}.png"
                page.mouse.move(0, 0)
                page.screenshot(path=str(path), animations="disabled")
                captures.append(
                    Capture(
                        path,
                        box["x"] + box["width"] / 2,
                        box["y"] + box["height"] / 2,
                        1,
                        "clickdoc",
                    )
                )
            get("#sourcePicker .buttons button").first.click()
            for name in (
                "导出与分享",
                "团队入门手册",
                "录制前的准备",
                "快捷键一览",
                "图片标注指南",
            ):
                lib.create(name)
            pid = lib.create("如何录制操作指南", captures)
            draft = lib.read(pid)["draft"]
            for step, title in zip(
                draft["doc"]["steps"], ("新建录制", "填写项目名称", "开始倒计时")
            ):
                step["title"] = title
            draft["doc"]["steps"][0]["description"] = (
                "在项目库左侧点击「新建录制」，选择要录制的窗口或屏幕区域。"
            )
            draft["revision"] = 2
            lib.save(pid, draft, 1)
            lib.export(pid, root / "out")
            page.reload()
            expect(get("#cards article")).to_have_count(6)
            get("#cards img").first.evaluate("el=>el.decode()")
            shot("library-light")
            get("#draftProjects").click()
            expect(get("#cards article")).to_have_count(5)
            get("#publishedProjects").click()
            expect(get("#cards article")).to_have_count(1)
            get("#allProjects").click()
            expect(get("#cards article")).to_have_count(6)
            select("dark")
            page.emulate_media(color_scheme="light")
            expect(get("html")).to_have_attribute("data-tone", "dark")
            shot("library-dark")
            get("button[data-layout=list]").click()
            expect(get("#cards")).to_have_attribute("data-layout", "list")
            page.keyboard.press("ControlOrMeta+f")
            expect(get("#search")).to_be_focused()
            get("#search").fill("录制")
            expect(get("#cards article")).to_have_count(2)
            get("#search").fill("")
            shot("list-dark")
            get("#record").click()
            expect(get("#sourcePicker")).to_be_visible()
            shot("record-dark")
            page.keyboard.press("Escape")
            get("#cards a").first.click()
            expect(get("#picture")).to_be_visible()
            get("#base").evaluate("el=>el.decode()")
            expect(get("html")).to_have_attribute("data-tone", "dark")
            page.keyboard.press("r")
            expect(get("[data-tool=rect]")).to_have_attribute("aria-pressed", "true")
            get("#name").focus()
            page.keyboard.press("a")
            expect(get("[data-tool=rect]")).to_have_attribute("aria-pressed", "true")
            get("#name").fill("新建录制")
            get("[data-tool=move]").click()
            expect(get("#draftStatus")).to_have_text("已保存到本地")
            assert get("#title").evaluate("el=>el.scrollWidth <= el.clientWidth + 1")
            shot("editor-dark")
            get("#appearanceToggle").click()
            shot("options-dark")
            page.keyboard.press("Escape")
            expect(get("#appearancePanel")).to_be_hidden()
            get("#preview").click()
            expect(get("#html .manual")).to_be_visible()
            palette = get("#html .manual").evaluate("el=>getComputedStyle(el).backgroundColor")
            select("system")
            expect(get("html")).to_have_attribute("data-tone", "light")
            expect(get("#html .manual")).to_have_css("background-color", palette)
            get("#preview").click()
            shot("editor-light")
            for width in (920, 820, 390):
                page.set_viewport_size({"width": width, "height": 780})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            get("#home").click()
            expect(get("#cards article")).to_have_count(6)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
        finally:
            page.close()
            server.shutdown()
            lib.close()


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CLICKDOC_CHROMIUM"))
        try:
            run(Path(temp), browser)
            print("Appearance, library layout, filters, shortcuts and preview passed.")
        finally:
            browser.close()
