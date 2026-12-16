"""Exercise the local project UI with Chromium, synthetic images and a simulated recorder."""

import os
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from clickdoc.projects import Library
from clickdoc.recorder import Capture
from clickdoc.reviewer.library import LibraryServer
from clickdoc.window import Window


def run(root, browser):
    lib = Library(root / "private")
    a, b = root / "a.png", root / "b.png"
    Image.new("RGB", (640, 400), "#cef4e4").save(a)
    Image.new("RGB", (320, 200), "#fcddbf").save(b)
    page = browser.new_page(viewport={"width": 1360, "height": 820})
    page.set_default_timeout(4500)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on(
        "response", lambda r: print("HTTP error", r.url, r.status) if r.status >= 400 else None
    )
    get = page.locator

    def saved():
        expect(get("#draftStatus")).to_have_text("已保存到本地")

    def ready():
        expect(get("#picture")).to_be_visible()
        expect(get("#base")).not_to_have_attribute("aria-busy", "true")
        get("#base").evaluate("el=>el.decode()")

    def upload(button, path):
        previous = get(".item.active").get_attribute("data-id")
        with page.expect_file_chooser() as f:
            get(button).click()
        f.value.set_files(str(path))
        expect(get(".item.active")).not_to_have_attribute("data-id", previous)
        ready()

    def fill(dialog_text):
        expect(get("#projectDialog")).to_be_visible()
        get("#projectDialog input").fill(dialog_text)
        get("#projectDialog [type=submit]").click()

    def shot(name):
        if os.environ.get("CLICKDOC_SHOTS"):
            page.screenshot(path=os.environ["CLICKDOC_SHOTS"] + "/" + name + ".png")

    def mock_run(self, report, stop):
        self.captures.append(Capture(a, 100, 75, 1, "Mock App"))
        report("已录制第 1 步")

    with LibraryServer(lib) as server:
        t = Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            page.goto(server.url)
            expect(get("#empty")).to_be_visible()
            expect(get("text=仅保存在本机")).to_have_count(0)
            shot("empty")
            get("#new").click()
            fill("员工手册")
            expect(get("#note")).to_be_visible()
            get(".item").hover()
            expect(get(".removeStep")).to_have_css("opacity", "1")
            widths = []
            for title in ("123", "安装  clickdoc", "操作指南", "", "长标题" * 50, "123"):
                get("#title").fill(title)
                widths.append(get("#title").bounding_box()["width"])
                if title == "操作指南":
                    shot("title")
                offset = page.evaluate("""() => {
                    const input = document.querySelector('#title');
                    const rect = input.getBoundingClientRect(), style = getComputedStyle(input);
                    const ctx = document.createElement('canvas').getContext('2d');
                    ctx.font = style.font;
                    const width = ctx.measureText(input.value || input.placeholder).width;
                    const pen = document.querySelector('.guide i svg').getBoundingClientRect();
                    return pen.left - Math.min(rect.left + 12 + width + 8, rect.right - 10 - pen.width);
                }""")
                assert abs(offset) < 2, (title, offset)
            assert (
                widths[0] == widths[-1] < widths[2] == widths[3] < widths[1] < widths[4] <= 500
            )
            expect(get("#title")).to_have_css("outline-style", "none")
            icon = get(".guide i svg").bounding_box()
            get("#name").focus()
            page.mouse.click(icon["x"] + 8, icon["y"] + 8)
            expect(get("#title")).to_be_focused()
            get("#name").fill("准备")
            get("#desc").fill("请先打开窗口")
            saved()
            shot("note")
            get("#insert").click()
            upload("#import", a)
            expect(get("button[data-view=full]")).to_have_attribute("aria-pressed", "true")
            expect(get(".item")).to_have_count(2)
            first = get(".item").first
            remove = first.locator(".removeStep")
            get("#title").hover()
            expect(remove).to_have_css("opacity", "0")
            first.hover()
            expect(remove).to_have_css("opacity", "1")
            shot("hover")
            remove.click()
            expect(get("#position")).to_have_text("01 / 01")
            expect(get(".item.active .thumb span")).to_have_text("Step 1")
            get(".item").hover()
            expect(remove).to_have_css("opacity", "1")
            shot("single")
            get("#preview").click()
            first.hover()
            remove.click()
            expect(get("#emptySteps")).to_be_visible()
            expect(get("#count")).to_have_text("0")
            expect(get("#save")).to_be_disabled()
            saved()
            get("#undo").click()
            ready()
            get("#undo").click()
            expect(get("#position")).to_have_text("02 / 02")
            get(".item.active").hover()
            get(".item.active .removeStep").click()
            expect(get("#name")).to_have_value("准备")
            get("#undo").click()
            ready()
            get("#batch").click()
            expect(remove).to_be_hidden()
            get("#batch").click()
            get("#title").fill("员工手册")
            get('[data-tool="rect"]').click()
            box = get("#overlay").bounding_box()
            page.mouse.move(box["x"] + 100, box["y"] + 80)
            page.mouse.down()
            page.mouse.move(box["x"] + 340, box["y"] + 180, steps=4)
            page.mouse.up()
            expect(get("#marks .mark")).to_have_count(1)
            get("#marks .locate").click()
            page.keyboard.press("ControlOrMeta+c")
            expect(get("#notice")).to_contain_text("标注已复制")
            get("#insert").click()
            upload("#import", b)
            page.keyboard.press("ControlOrMeta+v")
            expect(get("#marks .mark")).to_have_count(1)
            saved()
            pid = lib.summaries()[0]["id"]

            def steps():
                return lib.read(pid)["draft"]["doc"]["steps"]

            rect = steps()[1]["edits"]["marks"][0]
            assert steps()[2]["edits"]["marks"][0]["points"] == [50, 40, 171, 91], rect
            get("#duplicate").click()
            ready()
            get("#name").fill("副本")
            upload("#replace", a)
            expect(get("#percent")).to_have_attribute(
                "title", "640 × 400 px · 点击按原始尺寸显示"
            )
            saved()
            assert steps()[3]["asset"] != steps()[2]["asset"]
            assert steps()[3]["edits"]["marks"][0]["points"] == [100, 80, 342, 182]
            get("#undo").click()
            expect(get("#percent")).to_have_attribute(
                "title", "320 × 200 px · 点击按原始尺寸显示"
            )
            get("#redo").click()
            expect(get("#percent")).to_have_attribute(
                "title", "640 × 400 px · 点击按原始尺寸显示"
            )
            get("#insert").click()
            get("#positionChoice").select_option("1")
            get("#textStep").click()
            get("#name").fill("第二步")
            saved()
            page.reload()
            expect(get("#name")).to_have_value("第二步")
            expect(get(".item")).to_have_count(5)
            get(".item").nth(2).click()
            ready()
            shot("edit")
            get("#insert").click()
            get("#additional").click()
            expect(get("#sourcePicker h2")).to_have_text("补录步骤")
            page.keyboard.press("Escape")
            expect(get("#sourcePicker")).to_have_count(0)
            get("#batch").click()
            expect(get("#recordMore")).to_be_hidden()
            get("#batch").click()
            expect(get("#insert + #recordMore")).to_be_visible()
            get("#recordMore").click()
            expect(get("#insertDialog")).to_be_hidden()
            expect(get("#sourcePicker h2")).to_have_text("补录步骤")
            get("#sourcePicker [type=submit]").click()
            assert server.pending.wait(2)
            assert server.job.params["position"] == 3
            with (
                patch("clickdoc.reviewer.library.prepare_desktop"),
                patch(
                    "clickdoc.reviewer.library.active_window",
                    return_value=Window(1, 1, "App", "mock", 0, 0, 640, 400),
                ),
                patch.dict(sys.modules, {"pynput": SimpleNamespace(mouse=None)}),
                patch.object(server.job.stop, "wait", return_value=False),
                patch("clickdoc.reviewer.library.Recorder.run", mock_run),
            ):
                server.job.run(lib, lambda _: None)
            expect(get(".item")).to_have_count(6)
            expect(get("#window")).to_have_value("Mock App")
            expect(get("button[data-view=full]")).to_have_attribute("aria-pressed", "true")
            expect(get("#rail h2")).to_have_text("共 6 步")
            get("#ringRow .locate").click()
            page.keyboard.press("ControlOrMeta+c")
            get(".item").nth(4).click()
            ready()
            page.keyboard.press("ControlOrMeta+v")
            saved()
            assert steps()[4]["point"] == [50, 38]
            assert steps()[4]["edits"]["ring"] == 100
            get("#undo").click()
            expect(get("#ringControl")).to_be_hidden()
            # Exercise drop and paste via synthetic PNG files, leaving the system clipboard alone.
            for event in ("drop", "paste"):
                page.evaluate(
                    """([event,bytes])=>{
                    const files=new DataTransfer();
                    files.items.add(new File([new Uint8Array(bytes)], 'test.png', {type:'image/png'}));
                    document.body.dispatchEvent(event==='drop'
                      ? new DragEvent(event,{dataTransfer:files,bubbles:true,cancelable:true})
                      : new ClipboardEvent(event,{clipboardData:files,bubbles:true,cancelable:true}));
                }""",
                    [event, list(a.read_bytes())],
                )
                expect(get(".item")).to_have_count(7)
                ready()
                saved()
                get("#undo").click()
                expect(get(".item")).to_have_count(6)
            get("#preview").click()
            get('[data-format="markdown"]').click()
            expect(get("#html .readme-body img[data-number]")).to_have_count(4)
            expect(get("#html .readme-body [data-step]")).to_have_count(6)
            get("[data-format=pdf]").click()
            expect(get("#pdfPages img").first).to_be_visible(timeout=16000)
            get("#pdfPages img").first.evaluate("i=>i.decode()")
            get("#preview").click()
            for i in (1, 2):
                dest = root / f"output-{i}"
                get("#save").click()
                get("#editPath").click()
                get("#destination").fill(str(dest))
                get("#exportDialog button[type=submit]").click()
                expect(get("#exported")).to_be_visible()
                get("#exported [data-close]").click()
                assert (dest / "guide.html").read_text().count("data:image/png") == 4
                if i == 1:
                    get("#name").fill("更新内容")
            assert "更新内容" in (dest / "README.md").read_text(encoding="utf-8")
            get("#name").fill("再次导出")
            saved()
            page.reload()
            expect(get("#name")).to_have_value("再次导出")
            get("#save").click()
            expect(get("#chooseFolder")).to_have_attribute("title", str(dest.resolve()))
            get("#exportDialog button[type=submit]").click()
            expect(get("#replaceExport")).to_be_visible()
            get("#replaceExport [value=cancel]").click()
            assert "再次导出" not in (dest / "README.md").read_text(encoding="utf-8")
            get("#exportDialog button[type=submit]").click()
            get("#replaceExport [value=replace]").click()
            expect(get("#exported")).to_be_visible()
            get("#exported [data-close]").click()
            assert "再次导出" in (dest / "README.md").read_text(encoding="utf-8")
            get("#home").click()
            expect(get("article")).to_have_count(1)
            expect(get(".published")).to_be_visible()
            get("#search").fill("不存在")
            expect(get("#noResults")).to_be_visible()
            get("#search").fill("")
            get(".more").click()
            get(".rename").click()
            fill("重命名测试")
            expect(get("article h2")).to_have_text("重命名测试")
            shot("library")
            get("article a").click()
            expect(get("#title")).to_have_value("重命名测试")
            for width in [820, 390]:
                page.set_viewport_size({"width": width, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth") <= width
            get("#batch").click()
            get("#all").click()
            get("#deleteMany").click()
            saved()
            page.reload()
            expect(get("#emptySteps")).to_be_visible()
            get("#startSteps").click()
            expect(get("#clone")).to_be_hidden()
            get("#textStep").click()
            get("#name").fill("重新添加")
            saved()
            expect(get("#save")).to_be_enabled()
            get("#home").click()
            get(".more").click()
            get(".danger").click()
            get("#projectDialog [type=submit]").click()
            expect(get("#empty")).to_be_visible()
            assert not lib.summaries()
            get("#trash").click()
            get(".restoreDeleted").click()
            expect(get("article a")).to_have_attribute("href", re.compile(r"p/.+"))
            get(".more").click()
            get(".rollback").click()
            get("#projectDialog [type=submit]").click()
            expect(get("#projectDialog")).to_be_hidden()
            assert not errors, errors
        except Exception:
            print("Page errors", errors)
            print(get("body").inner_text()[:750])
            shot("failure")
            raise
        finally:
            server.shutdown()
    lib.close()


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CLICKDOC_CHROMIUM"))
        try:
            run(Path(temp), browser)
            print("Project library, editing, recording and re-export passed.")
        finally:
            browser.close()
