"""Optional end-to-end check with a real local reviewer and headless Chromium."""

import base64
import io
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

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
    with ReviewServer(root / "default", "创建项目与邀请成员", caps, View.BOTH) as server:
        t = Thread(target=server.serve_forever, daemon=True)
        t.start()
        get = page.locator

        def ready():
            expect(get("#picture")).to_be_visible()
            expect(get("#base")).not_to_have_attribute("aria-busy", "true")
            get("#base").evaluate("i=>i.decode()")

        def text_style(label):
            return label.evaluate("""el => {
                const s=getComputedStyle(el), r=el.getBoundingClientRect();
                return [r.x,r.y,r.width,r.height,s.font,s.lineHeight,s.padding,s.color,
                        s.backgroundColor,s.textShadow,el.scrollLeft,el.scrollTop];
            }""")

        def drag(x1, y1, x2, y2):
            ready()
            box = get("#overlay").bounding_box()
            page.mouse.move(box["x"] + box["width"] * x1, box["y"] + box["height"] * y1)
            page.mouse.down()
            page.mouse.move(
                box["x"] + box["width"] * x2, box["y"] + box["height"] * y2, steps=8
            )
            page.mouse.up()

        def hover(x, y):
            ready()
            box = get("#overlay").bounding_box()
            page.mouse.move(box["x"] + box["width"] * x, box["y"] + box["height"] * y)

        def remove_and_undo(kind, x, y):
            hover(x, y)
            button = get("#removeMark")
            expect(button).to_have_attribute("aria-label", "删除" + kind)
            button.click()
            ready()
            expect(get("#marks .mark")).to_have_count(3)
            get("#undo").click()
            ready()
            expect(get("#marks .mark")).to_have_count(4)

        def transform(kind, x, y):
            hover(x, y)
            handle = get("#resizeMark")
            expect(handle).to_have_attribute("aria-label", "缩放" + kind)
            frame = get("#selection")
            before = frame.bounding_box()
            drag(x, y, x + 0.025, y + 0.045)
            ready()
            moved = frame.bounding_box()
            assert moved["x"] > before["x"] + 10 and moved["y"] > before["y"] + 10, kind
            corner = handle.bounding_box()
            page.mouse.move(corner["x"] + 7, corner["y"] + 7)
            page.mouse.down()
            page.mouse.move(corner["x"] + 35, corner["y"] + 29, steps=6)
            page.mouse.up()
            ready()
            after = frame.bounding_box()
            assert after["width"] > moved["width"] + 8, kind
            if kind == "打码":
                get("#undo").click()
                get("#undo").click()
                ready()

        def interrupted_resize(reason):
            overlay = get("#overlay")
            rect = get("#artwork rect")
            original = rect.get_attribute("width")
            hover(0.8, 0.77)
            corner = get("#resizeMark").bounding_box()
            x, y = corner["x"] + 7, corner["y"] + 7
            overlay.evaluate("""el => el.addEventListener('gotpointercapture',
                e => el.dataset.pointer = e.pointerId, {once:true})""")
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 22, y + 18, steps=4)
            pointer = int(overlay.get_attribute("data-pointer"))
            final = rect.get_attribute("width")
            assert int(final) > int(original)
            if reason == "lost":
                # The release now lands on the moving handle, a sibling of the SVG.
                overlay.evaluate("(el, id) => el.releasePointerCapture(id)", pointer)
            elif reason == "blur":
                page.evaluate("window.dispatchEvent(new Event('blur'))")
            elif reason == "escape":
                page.keyboard.press("Escape")
            else:
                # Simulate a missed release followed by a hover or a second press.
                overlay.dispatch_event(
                    reason,
                    {
                        "pointerId": pointer,
                        "pointerType": "mouse",
                        "isPrimary": True,
                        "button": 0,
                        "buttons": 1 if reason == "pointerdown" else 0,
                        "clientX": x - 100,
                        "clientY": y - 80,
                    },
                )
            if reason != "lost":
                page.mouse.move(x - 50, y - 40)
            page.mouse.up()
            hover(0.5, 0.5)
            if reason != "escape":
                assert rect.get_attribute("width") == final, reason
                get("#undo").click()
            assert rect.get_attribute("width") == original, reason

        try:
            # Simulate the old process serving a new script from disk.
            def legacy_data(route):
                data = route.fetch().json()
                del data["markKinds"]
                route.fulfill(json=data)

            page.route("**/data", legacy_data)
            page.goto(server.url)
            ready()
            get("#batch").click()
            get("#all").click()
            get("#deleteMany").click()
            expect(get("#emptySteps")).to_be_visible()
            expect(get("#draftStatus")).to_have_text("草稿已保存")
            page.reload()
            expect(get("#startSteps")).to_be_visible()
            get("#startSteps").click()
            expect(get(".item")).to_have_count(5)
            expect(get("#draftStatus")).to_have_text("草稿已保存")
            ready()
            expect(get("[data-tool=brush]")).to_be_disabled()
            expect(get("[data-tool=ellipse]")).to_be_disabled()
            expect(get("[data-tool=rect]")).to_be_enabled()
            page.unroute("**/data", legacy_data)
            page.reload()
            ready()
            expect(get("[data-tool=brush]")).to_be_enabled()
            ring = get("#overlay circle").first
            expect(ring).to_have_attribute("cx", "1550")
            drag(0.3, 0.8, 0.3, 0.8)
            drag(0.5, 0.6, 0.7, 0.8)
            drag(0.86, 0.1, 0.862, 0.102)
            expect(ring).to_have_attribute("cx", "1550")
            expect(ring).to_have_attribute("cy", "114")
            expect(get("#undo")).to_be_disabled()

            handle = get("#resizeMark").bounding_box()
            page.mouse.move(handle["x"] + 7, handle["y"] + 7)
            page.mouse.down()
            page.mouse.move(handle["x"] + 25, handle["y"] + 25, steps=6)
            page.mouse.up()
            assert int(get("#ringSize").input_value()) > 100
            assert float(ring.get_attribute("r")) > 37
            expect(ring).to_have_attribute("cx", "1550")
            get("#removeMark").click()
            expect(ring).to_have_count(0)
            expect(get("#toggleRing")).to_have_text("恢复点击圈")
            assert get("#toggleRing").evaluate("b => b.scrollWidth <= b.clientWidth")
            get("#toggleRing").click()
            expect(ring).to_have_attribute("r", "37")
            expect(get("#toggleRing")).to_have_css("border-radius", "50%")
            get("#undo").click()
            expect(ring).to_have_count(0)
            get("#undo").click()
            assert float(ring.get_attribute("r")) > 37
            get("#ringSize").press("Home")
            expect(ring).to_have_attribute("r", "17")
            get("#undo").click()
            assert float(ring.get_attribute("r")) > 37

            # A failed redraw keeps the previous bitmap and the new mask.
            def reject_mask(route):
                if route.request.post_data_json["mode"] == "editor":
                    route.fulfill(status=400, json={"error": "test rejection"})
                else:
                    route.continue_()

            page.route("**/render", reject_mask)
            initial_src = get("#base").get_attribute("src")
            get("[data-tool=mask]").click()
            drag(0.35, 0.26, 0.43, 0.38)
            expect(get("#notice")).to_contain_text("test rejection")
            expect(get("#base")).to_have_attribute("src", initial_src)
            expect(get("#picture .pending-marks rect")).to_be_visible()
            expect(get("#loading")).to_be_hidden()
            page.unroute("**/render", reject_mask)
            get("#undo").click()
            ready()
            expect(get("#picture .pending-marks")).to_have_count(0)

            # A quick drag may have just one move, or none before the release.
            get(".thumb").nth(2).click()
            ready()
            get("[data-tool=rect]").click()
            overlay = get("#overlay")
            rectangles = get("#artwork rect")
            box = overlay.bounding_box()
            x, y = box["x"] + 60, box["y"] + 60
            for index, loss in enumerate(("none", "before-move", "before-up")):
                left = x + 150 * index
                page.mouse.move(left, y)
                overlay.evaluate("""el => el.addEventListener('pointerdown',
                    e => el.dataset.pointer = e.pointerId, {once:true})""")
                page.mouse.down()
                release = "el => el.releasePointerCapture(Number(el.dataset.pointer))"
                if loss == "before-move":
                    overlay.evaluate(release)
                page.mouse.move(left + 100, y + 70)
                if loss == "before-up":
                    overlay.evaluate(release)
                page.mouse.up()
                expect(rectangles).to_have_count(index + 1)
                assert abs(rectangles.nth(index).bounding_box()["width"] - 100) < 4

            # Release coordinates take precedence over a preceding unpressed
            # move. The last gesture gets no pointerup and uses the move alone.
            overlay.evaluate("""el => {
                const {x, y} = el.getBoundingClientRect();
                function send(type, dx, dy) {
                    el.dispatchEvent(new PointerEvent(type, {
                        pointerId: 99, pointerType: 'mouse', isPrimary: true,
                        buttons: type === 'pointerdown' ? 1 : 0, bubbles: true,
                        clientX: x + dx, clientY: y + dy
                    }));
                }
                send('pointerdown', 60, 220);
                send('pointerup', 160, 290);
                send('pointerdown', 310, 290);
                send('pointermove', 310, 290);
                send('pointerup', 210, 220);
                send('pointerdown', 360, 220);
                send('pointermove', 460, 290);
            }""")
            expect(rectangles).to_have_count(6)
            for remaining in reversed(range(6)):
                get("#undo").click()
                expect(rectangles).to_have_count(remaining)

            # Names are local to one screenshot. Hover temporarily overrides selection.
            get(".thumb").nth(1).click()
            get("[data-tool=rect]").click()
            drag(0.08, 0.12, 0.19, 0.23)
            drag(0.74, 0.72, 0.90, 0.85)
            first_rect = get('[aria-label="定位矩形 01"]')
            second_rect = get('[aria-label="定位矩形 02"]')
            expect(first_rect).to_have_text("矩形 01")
            expect(second_rect).to_have_text("矩形 02")
            expect(get("#marks .locate small")).to_have_count(0)
            first_rect.click()
            frame = get("#selection")
            expect(frame).to_have_attribute("data-label", "矩形 01")
            left = frame.bounding_box()["x"]
            second_rect.hover()
            expect(frame).to_have_attribute("data-label", "矩形 02")
            assert frame.bounding_box()["x"] > left + 200
            get("#name").hover()
            expect(frame).to_have_attribute("data-label", "矩形 01")
            hover(0.80, 0.72)
            expect(get("#marks .highlighted")).to_contain_text("矩形 02")
            get("#percent").click()
            second_rect.click()
            expect(frame).to_be_in_viewport(ratio=0.99)
            get("#fit").click()
            get('[aria-label="移除矩形 01"]').click()
            expect(first_rect).to_have_count(0)
            expect(second_rect).to_be_visible()
            get("#undo").click()
            expect(first_rect).to_be_visible()
            get("#redo").click()
            expect(second_rect).to_be_visible()
            get("[data-tool=crop]").click()
            drag(0.02, 0.02, 0.6, 0.6)
            get("#applyCrop").click()
            expect(second_rect).to_contain_text("裁剪外")
            get("#restore").click()
            ready()
            second_rect.click()
            blue = get('[aria-label="蓝色"]')
            thick = get('[data-stroke="6"]')
            blue.click()
            thick.click()
            expect(blue).to_have_attribute("aria-pressed", "true")
            expect(thick).to_have_attribute("aria-pressed", "true")
            # The first resize used to wrap the footer and recenter the image.
            page.set_viewport_size({"width": 820, "height": 700})
            get("[data-tool=move]").click()
            hover(0.8, 0.77)
            base = get("#base")
            initial_box = base.bounding_box()
            initial_src = base.get_attribute("src")
            corner = get("#resizeMark").bounding_box()
            page.mouse.move(corner["x"] + 7, corner["y"] + 7)
            page.mouse.down()
            page.mouse.move(corner["x"] + 27, corner["y"] + 20, steps=6)
            assert base.bounding_box() == initial_box
            page.mouse.up()
            ready()
            assert base.bounding_box() == initial_box
            expect(base).to_have_attribute("src", initial_src)
            get("#undo").click()
            page.set_viewport_size({"width": 1440, "height": 890})
            for reason in ("lost", "blur", "pointermove", "pointerdown", "escape"):
                interrupted_resize(reason)
            # Select an existing rectangle with the ellipse tool. Its styles
            # should be shown without changing the next ellipse's defaults.
            ellipse = get("[data-tool=ellipse]")
            ellipse.click()
            drag(0.8, 0.77, 0.8, 0.77)
            expect(frame).to_have_attribute("data-label", "矩形 02")
            expect(ellipse).to_have_attribute("aria-pressed", "true")
            expect(blue).to_have_attribute("aria-pressed", "true")
            expect(thick).to_have_attribute("aria-pressed", "true")
            drag(0.8, 0.77, 0.83, 0.8)
            expect(get("#marks .mark")).to_have_count(1)
            expect(ellipse).to_have_attribute("aria-pressed", "true")
            drag(0.42, 0.44, 0.6, 0.62)
            expect(get("#artwork ellipse")).to_have_attribute("stroke", "#ed2436")
            hover(0.8, 0.8)
            page.keyboard.down("Alt")
            page.mouse.down()
            page.keyboard.up("Alt")
            hover(0.85, 0.85)
            page.mouse.up()
            expect(get("#artwork ellipse")).to_have_count(2)
            for _ in range(3):
                get("#undo").click()
            second_rect.click()
            expect(ellipse).to_have_attribute("aria-pressed", "true")
            page.keyboard.press("Control+d")
            expect(frame).to_have_attribute("data-label", "矩形 03")
            left = frame.bounding_box()["x"]
            page.keyboard.press("Shift+ArrowLeft")
            page.keyboard.press("ArrowLeft")
            moved = left - frame.bounding_box()["x"]
            assert abs(moved - 11 * get("#overlay").bounding_box()["width"] / 1800) < 0.1
            page.keyboard.press("Delete")
            expect(get("#marks .mark")).to_have_count(1)
            get("#undo").click()
            expect(get("#marks .mark")).to_have_count(2)
            page.keyboard.press("f")
            expect(get("#properties")).to_be_hidden()
            expect(get("#rail")).to_be_hidden()
            page.keyboard.press("Escape")
            expect(get("#properties")).to_be_visible()
            get("#name").fill("草稿标题")
            get("#name").press("ArrowLeft")
            expect(get("#position")).to_have_text("02 / 05")
            get("[data-tool=text]").click()
            # The crop moved the click marker to this point. It takes priority
            # even with text active, unless Alt is held at pointerdown.
            drag(0.32, 0.35, 0.32, 0.35)
            expect(get("#labelText")).to_be_hidden()
            expect(get("#resizeMark")).to_have_attribute("aria-label", "缩放点击圈")
            page.keyboard.down("Alt")
            drag(0.32, 0.35, 0.32, 0.35)
            page.keyboard.up("Alt")
            get("#labelText").fill("输入中的文字")
            get('[aria-label="绿色"]').click()
            expect(get("#labelText")).to_be_focused()
            expect(get("#labelText")).to_have_css("color", "rgb(9, 133, 79)")
            expect(get("#draftStatus")).to_have_text("草稿已保存")
            page.close()
            page = browser.new_page(viewport={"width": 1440, "height": 890})
            page.on("pageerror", lambda e: errors.append(str(e)))
            get = page.locator
            ring = get("#overlay circle").first
            page.goto(server.url)
            ready()
            expect(get("#draftStatus")).to_have_text("草稿已恢复")
            expect(get("#position")).to_have_text("02 / 05")
            expect(get("#name")).to_have_value("草稿标题")
            expect(get("#textLayer textarea")).to_have_value("输入中的文字")
            expect(get("#textLayer textarea")).to_have_css("color", "rgb(9, 133, 79)")
            get('[aria-label="定位矩形 03"]').click()
            expect(get('#colors [aria-pressed="true"]')).to_have_attribute("aria-label", "蓝色")
            expect(get('#strokes [aria-pressed="true"]')).to_have_attribute("data-stroke", "6")
            page.keyboard.press("Meta+d")
            # Wait for the reordered rows to settle under the stationary mouse.
            page.evaluate(
                "() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))"
            )
            expect(get("#selection")).to_have_attribute("data-label", "矩形 04")
            page.keyboard.press("Backspace")
            expect(get("#marks .mark")).to_have_count(3)
            get(".thumb").first.click()
            ready()
            expect(get("#marks .mark")).to_have_count(0)
            get("#name").fill("点击新建项目")
            get("#desc").fill("在工作台右上角，点击「New project」。")
            get("#window").fill("")
            # Hold the next render until we have inspected the intermediate
            # frame. Both images must stay visible under immediate redactions.
            images = [get("#base"), get(".thumb img").first]
            for image in images:
                expect(image).to_have_attribute("src", re.compile("blob:.*"))
                expect(image).not_to_have_attribute("aria-busy", "true")
            before = [image.get_attribute("src") for image in images]
            with server.preview_slots, server.preview_slots:
                get("[data-tool=mask]").click()
                drag(0.35, 0.26, 0.43, 0.38)
                for image, url in zip(images, before):
                    expect(image).to_have_attribute("aria-busy", "true")
                    expect(image).to_be_visible()
                    expect(image).to_have_attribute("src", url)
                expect(get("#loading")).to_be_hidden()
                expect(get("#picture .pending-marks rect")).to_be_visible()
                expect(get(".thumb .pending-marks rect").first).to_be_visible()
            ready()
            for image, url in zip(images, before):
                expect(image).not_to_have_attribute("aria-busy", "true")
                assert image.get_attribute("src") != url
            expect(get(".pending-marks")).to_have_count(0)
            get("[data-tool=arrow]").click()
            drag(0.6, 0.17, 0.75, 0.1)
            ready()
            get("[data-tool=rect]").click()
            drag(0.25, 0.07, 0.41, 0.13)
            ready()
            expect(get('[aria-label="定位矩形 01"]')).to_be_visible()
            get("[data-tool=text]").click()
            drag(0.63, 0.12, 0.63, 0.12)
            editor = get("#picture #labelText")
            expect(editor).to_be_focused()
            expect(editor).to_have_css("background-color", "rgba(0, 0, 0, 0)")
            editor.fill("点这里")
            editor.press("Shift+Enter")
            editor.press("a")
            expect(editor).to_have_value("点这里\na")
            editor.press("Enter")
            ready()
            get('[aria-label="修改标注文字"]').click()
            get("#labelText").fill("新建项目")
            # Text stays in place during editing and while thumbnails render.
            expect(editor).to_have_css("color", "rgb(237, 36, 54)")
            style = text_style(editor)
            with server.preview_slots, server.preview_slots:
                editor.press("Enter")
                label = get("#textLayer .canvas-text").first
                expect(label).to_have_value("新建项目")
                assert text_style(label) == style
                box = label.bounding_box()
                page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                expect(editor).to_be_focused()
                expect(editor).to_have_value("新建项目")
                assert text_style(editor) == style
            expect(get("#removeMark")).to_have_attribute("aria-label", "删除文字")
            get("#removeMark").click()
            expect(editor).to_be_hidden()
            expect(get("#marks .mark")).to_have_count(3)
            get("#undo").click()
            expect(get("#marks .mark")).to_have_count(4)
            get('[aria-label="修改标注文字"]').click()
            assert text_style(editor) == style
            editor.fill("取消")
            editor.press("Escape")
            ready()
            expect(get("#marks")).to_contain_text("新建项目")
            remove_and_undo("文字", 0.65, 0.15)
            remove_and_undo("矩形", 0.34, 0.1)
            remove_and_undo("打码", 0.39, 0.3)
            remove_and_undo("箭头", 0.73, 0.11)
            # Consecutive clicks move an empty input or commit and start another.
            expect(get("[data-tool=text]")).to_have_attribute("aria-pressed", "true")
            drag(0.22, 0.75, 0.22, 0.75)
            first = editor.bounding_box()
            drag(0.54, 0.75, 0.54, 0.75)
            expect(editor).to_be_focused()
            assert editor.bounding_box()["x"] > first["x"] + 100
            expect(get("#marks .mark")).to_have_count(4)
            editor.fill("未提交")
            get("#removeMark").click()
            expect(editor).to_be_hidden()
            expect(get("#marks .mark")).to_have_count(4)
            drag(0.54, 0.75, 0.54, 0.75)
            editor.fill("连续输入")
            drag(0.22, 0.75, 0.22, 0.75)
            expect(editor).to_be_focused()
            expect(editor).to_have_value("")
            expect(get("#marks")).to_contain_text("连续输入")
            editor.fill("第二处")
            editor.press("Enter")
            expect(get("#marks .mark")).to_have_count(6)
            expect(get("[data-tool=text]")).to_have_attribute("aria-pressed", "true")

            get("[data-tool=ellipse]").click()
            page.keyboard.down("Shift")
            drag(0.23, 0.48, 0.33, 0.62)
            page.keyboard.up("Shift")
            ready()
            circle = get("#selection").bounding_box()
            assert abs(circle["width"] - circle["height"]) < 1
            get("[data-tool=brush]").click()
            hover(0.55, 0.45)
            page.mouse.down()
            hover(0.62, 0.57)
            hover(0.69, 0.45)
            page.mouse.up()
            ready()
            expect(get("#marks .mark")).to_have_count(8)
            get('[aria-label="定位画笔 01"]').hover()
            expect(get("#overlay .path-highlight polyline")).to_be_visible()
            # A brush drag inside an existing ellipse moves it immediately.
            hover(0.27, 0.55)
            expect(get("#overlay .path-highlight")).to_have_count(0)
            expect(get("#overlay")).to_have_css("cursor", "grab")
            box = get("#overlay").bounding_box()
            page.mouse.down()
            expect(get("#selection")).to_be_visible()
            expect(get("#resizeMark")).to_have_attribute("aria-label", "缩放圆形")
            page.mouse.move(
                box["x"] + box["width"] * 0.32, box["y"] + box["height"] * 0.57, steps=6
            )
            page.mouse.up()
            ready()
            expect(get("#marks .mark")).to_have_count(8)
            get("#undo").click()
            ready()
            get("[data-tool=rect]").click()
            hover(0.65, 0.15)
            page.mouse.down(click_count=2)
            page.mouse.up(click_count=2)
            expect(editor).to_be_focused()
            editor.press("Escape")
            expect(get("[data-tool=rect]")).to_have_attribute("aria-pressed", "true")
            for tool, kind, x, y in [
                ("ellipse", "矩形", 0.31, 0.10),
                ("brush", "圆形", 0.27, 0.55),
                ("brush", "画笔", 0.62, 0.57),
                ("mask", "箭头", 0.73, 0.11),
                ("rect", "文字", 0.65, 0.15),
                ("text", "打码", 0.39, 0.3),
            ]:
                button = get(f"[data-tool={tool}]")
                button.click()
                transform(kind, x, y)
                expect(button).to_have_attribute("aria-pressed", "true")
                expect(get("#marks .mark")).to_have_count(8)
            drag(0.86, 0.1, 0.81, 0.09)
            assert float(ring.get_attribute("cx")) < 1500
            get("#resetPoint").click()
            expect(ring).to_have_attribute("cx", "1550")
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
            # Draw and transform on a cropped, zoomed canvas. The top-left
            # anchor of the final brush stroke is checked in the exported PNG.
            get("#plus").click()
            get("[data-tool=brush]").click()
            drag(0.39, 0.49, 0.45, 0.55)
            get("[data-tool=move]").click()
            transform("画笔", 0.42, 0.52)
            get("#fit").click()
            page.keyboard.press("Escape")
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
            # The same styled stroke should survive both reload and offline export.
            get('[aria-label="定位画笔 02"]').click()
            get('[aria-label="蓝色"]').click()
            get('[data-stroke="6"]').click()
            expect(get("#draftStatus")).to_have_text("草稿已保存")
            page.reload()
            ready()
            expect(get("#draftStatus")).to_have_text("草稿已恢复")
            expect(get("#count")).to_have_text("3")
            expect(get("#restore")).to_be_visible()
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
            for variant in ("full", "focus"):
                img = get(f'#html .readme-body img[data-number="1"][data-view="{variant}"]')
                img.scroll_into_view_if_needed()
                expect(img).to_have_attribute("src", re.compile("blob:.*"))
                img.evaluate("i=>i.decode()")
                assert img.evaluate(
                    "i=>Math.abs(i.height-i.width*i.naturalHeight/i.naturalWidth)<1.5"
                )
            expect(get("[data-format=source]")).to_have_count(0)
            get("[data-format=pdf]").click()
            first = get("#pdfPages img").first
            expect(first).to_be_visible(timeout=16000)
            first.evaluate("i=>i.decode()")
            get("#preview").click()
            ready()
            for width, height in [(1050, 700), (820, 670), (390, 844)]:
                page.set_viewport_size({"width": width, "height": height})
                assert page.evaluate("document.documentElement.scrollWidth") <= width
            get("#save").click()
            expect(get("#editPath")).to_be_hidden()
            (root / "out").mkdir()
            with patch(
                "clickdoc.reviewer.delivery.choose_folder", return_value=root.resolve() / "out"
            ):
                get("#chooseFolder").click()
                expect(get("#chooseFolder strong")).to_have_text("out")
            get("#exportDialog [type=submit]").click()
            expect(get("#done")).to_be_visible()
            assert not (root / "default").exists()
            assert not errors
        finally:
            server.shutdown()
    page.context.set_offline(True)
    guide = root / "out/guide.html"
    page.goto(guide.resolve().as_uri())
    assert get("img").count() == 6
    md = (root / "out/README.md").read_text(encoding="utf-8")
    assert "step_01_focus.png" in md
    preview = Image.open(io.BytesIO(base64.b64decode(png.split(",")[1]))).convert("RGB")
    with Image.open(root / "out/assets/step_01.png") as full:
        assert not ImageChops.difference(full, preview).getbbox()
        assert full.getpixel((410, 337)) == (23, 28, 27)
        x, y = round(0.415 * full.width), round(0.535 * full.height)
        assert any(
            color == (37, 99, 235)
            for _, color in full.crop((x - 2, y - 2, x + 3, y + 3)).getcolors()
        )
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
