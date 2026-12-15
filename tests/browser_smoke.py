"""Optional end-to-end check with a real local reviewer and headless Chromium."""

import base64
import io
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from PIL import Image, ImageChops
from playwright.sync_api import expect, sync_playwright

from clickdoc.recorder import Capture, View
from clickdoc.reviewer.server import ReviewServer


def run(root, browser):
    page = browser.new_page(viewport={"width": 1440, "height": 890})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    caps = []
    for j in range(5):
        raw = root / f"raw_{j}.png"
        image = Image.new("RGB", (1800, 1120), (255, 240, j * 50))
        image.paste("magenta", (670, 320, 735, 380))
        image.save(raw)
        caps.append(Capture(raw, 1550, 114, 2, "Private window"))
    with ReviewServer(root / "out", "创建项目与邀请成员", caps, View.BOTH) as server:
        t = Thread(target=server.serve_forever, daemon=True)
        t.start()
        get = page.locator

        def ready():
            expect(get("#picture")).to_be_visible()
            get("#base").evaluate("i=>i.decode()")

        def drag(x1, y1, x2, y2):
            ready()
            box = get("#overlay").bounding_box()
            page.mouse.move(box["x"] + box["width"] * x1, box["y"] + box["height"] * y1)
            page.mouse.down()
            page.mouse.move(
                box["x"] + box["width"] * x2, box["y"] + box["height"] * y2, steps=8
            )
            page.mouse.up()

        try:
            page.goto(server.url)
            ready()
            get("#name").fill("点击新建项目")
            get("#desc").fill("在工作台右上角，点击「New project」。")
            get("#window").fill("")
            get("[data-tool=mask]").click()
            drag(0.35, 0.26, 0.43, 0.38)
            ready()
            get("[data-tool=arrow]").click()
            drag(0.6, 0.17, 0.75, 0.1)
            ready()
            get("[data-tool=rect]").click()
            drag(0.25, 0.07, 0.41, 0.13)
            ready()
            get("[data-tool=text]").click()
            drag(0.63, 0.12, 0.63, 0.12)
            get("#labelText").fill("点这里")
            get("#textForm .primary").click()
            ready()
            get('[aria-label="修改标注文字"]').click()
            get("#labelText").fill("新建项目")
            get("#textForm .primary").click()
            ready()
            get("[data-tool=move]").click()
            drag(0.86, 0.1, 0.81, 0.09)
            get("[data-tool=crop]").click()
            drag(0.16, 0.01, 0.98, 0.94)
            get("#applyCrop").click()
            ready()
            get("#undo").click()
            ready()
            assert get("#base").evaluate("i=>i.naturalWidth") == 1800
            get("#redo").click()
            ready()
            assert get("#base").evaluate("i=>i.naturalWidth") < 1800
            get("#plus").click()
            get("#fit").click()
            page.keyboard.press("ArrowDown")
            expect(get("#position")).to_have_text("02 / 05")
            page.keyboard.press("ArrowUp")
            expect(get("#position")).to_have_text("01 / 05")
            grips = get(".grip")
            b = grips.first.bounding_box()
            c = grips.nth(2).bounding_box()
            page.mouse.move(b["x"] + 5, b["y"] + 10)
            page.mouse.down()
            page.mouse.move(c["x"] + 5, c["y"] + 42, steps=18)
            page.mouse.up()
            expect(get("#position")).to_have_text("03 / 05")
            get("#batch").click()
            get(".item input").nth(0).check()
            get(".item input").nth(1).check()
            get("#deleteMany").click()
            expect(get("#count")).to_have_text("3")
            get("#undo").click()
            expect(get("#count")).to_have_text("5")
            get("#redo").click()
            expect(get("#count")).to_have_text("3")
            get("#preview").click()
            expect(get("#html img").first).to_have_attribute("src", re.compile("blob:.*"))
            get("#html img").first.evaluate("i=>i.decode()")
            get("#name").fill("创建项目 <button>")
            expect(get("#html h2").first).to_contain_text("创建项目 <button>")
            expect(get("#html img").first).to_have_attribute("src", re.compile("blob:.*"))
            get("#html img").first.evaluate("i=>i.decode()")
            png = get("#html img").first.evaluate(
                """i=>{const c=document.createElement('canvas');c.width=i.naturalWidth;c.height=i.naturalHeight;c.getContext('2d').drawImage(i,0,0);return c.toDataURL()}"""
            )
            get("[data-format=markdown]").click()
            expect(get("#markdown")).to_contain_text("step_01_focus.png")
            md = get("#markdown").text_content()
            get("#preview").click()
            ready()
            for width, height in [(1050, 700), (820, 670), (390, 844)]:
                page.set_viewport_size({"width": width, "height": height})
                assert page.evaluate("document.documentElement.scrollWidth") <= width
            get("#save").click()
            expect(get("#done")).to_be_visible()
            assert not errors
        finally:
            server.shutdown()
    page.context.set_offline(True)
    guide = root / "out/guide.html"
    page.goto(guide.resolve().as_uri())
    assert get("img").count() == 6
    assert (root / "out/README.md").read_text(encoding="utf-8") == md
    preview = Image.open(io.BytesIO(base64.b64decode(png.split(",")[1]))).convert("RGB")
    with Image.open(root / "out/assets/step_01.png") as full:
        assert not ImageChops.difference(full, preview).getbbox()
        assert full.getpixel((410, 337)) == (23, 28, 27)
    assert "Private window" not in md.split("## 2.")[0]
    assert (root / "out/assets/step_01.png").read_bytes() == base64.b64decode(
        get("img").first.get_attribute("src").split(",")[1]
    )
    assert not errors, errors


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CLICKDOC_CHROMIUM"))
        try:
            run(Path(temp), browser)
            print("Browser review and offline export passed.")
        finally:
            browser.close()
