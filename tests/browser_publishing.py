"""Exercise the editor, generated files and offline reader without real screen data."""

import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

from clickdoc.projects import Library
from clickdoc.recorder import Capture
from clickdoc.reviewer.library import LibraryServer


def exercise(page, lib, pid, root, url):
    get = page.locator
    page.set_default_timeout(6500)

    def check_proportions(selector):
        image = get(selector).first
        image.scroll_into_view_if_needed()
        expect(image).to_have_attribute("src", re.compile("blob:.*"))
        dims = image.evaluate("""async img=>{
            await img.decode();
            const {width,height}=img.getBoundingClientRect();
            return [width,height,img.naturalWidth,img.naturalHeight];
        }""")
        w, h, nw, nh = dims
        assert w > 0 and abs(h - w * nh / nw) < 1, dims
        return dims

    def shot(name):
        if os.getenv("CLICKDOC_SHOTS"):
            page.screenshot(path=os.environ["CLICKDOC_SHOTS"] + "/" + name + ".png")

    page.goto(url + "p/" + pid + "/")
    expect(get("#picture")).to_be_visible()
    for i, kind in enumerate(["tip", "note", "warning", "success"]):
        get(".item").nth(i).click()
        get("#name").fill(["创建项目", "上传截图", "隐藏敏感信息", "保存指南"][i])
        get("#desc").fill("按图中所示位置操作。")
        if i % 2 == 0:
            get("#addChapter").click()
            get("#chapter").fill("准备工作" if not i else "审核和导出")
        get("#addNotice").click()
        get("#noticeType").select_option(kind)
        get("#noticeText").fill("请先确认图片内容。 <tag>")
    get(".chapterBar").first.click()
    expect(get(".item:visible")).to_have_count(2)
    get(".chapterBar").first.click()
    expect(get(".item:visible")).to_have_count(4)
    get(".item").first.click()
    get("#designToggle").click()
    expect(get("#design")).to_be_visible()
    expect(get("#picture")).to_be_visible()
    expect(get("#proof")).to_be_hidden()
    get("#preview").click()
    for theme in ["professional", "minimal", "dark"]:
        get(f'[data-template="{theme}"]').click()
        expect(get("#html .manual." + theme)).to_be_visible()
    for key, value in [
        ("author", "设计团队"),
        ("version", "v1.3"),
        ("footer", "内部参考"),
        ("subtitle", "从截图到分享的四个步骤"),
    ]:
        get(f'[data-doc="{key}"]').fill(value)
    get("#accent").fill("#73d4c9")
    for field in ["cover", "logo"]:
        get(f'[data-art="{field}"] input').set_input_files(root / (field + ".png"))
        expect(get("#html img." + field)).to_be_visible()
    get("#design select[name=width]").select_option("960")
    get("#design select[name=quality]").select_option("85")
    expect(get("#html .toc a")).to_have_count(4)
    expect(get("#html .callout strong")).to_have_text(["提示", "注意", "警告", "成功"])
    expect(get("#html footer")).to_have_text("内部参考")
    expect(get("#draftStatus")).to_have_text("已保存到本地")
    expect(get('#html img[data-number="1"]')).to_have_attribute("src", re.compile("blob:.*"))
    shot("design")
    target = '#html .manual img[data-number="1"]'
    assert check_proportions(target)[2:] == [960, 540]
    expect(get("#html .hint, #html .shot input")).to_have_count(0)
    before = get("#paper").evaluate("el=>el.scrollTop")
    original = get(target).bounding_box()
    get(target).click()
    viewer = get("#html .viewer")
    expect(viewer).to_be_visible()
    photo = viewer.locator("img")
    assert photo.bounding_box()["width"] == 960
    assert photo.bounding_box()["height"] == 540
    assert get(target).bounding_box() == original
    shot("viewer")
    photo.click()
    expect(viewer.locator(".percent")).to_have_text("200%")
    assert photo.bounding_box()["width"] == 1920
    pane = viewer.locator(".viewport")
    left = pane.evaluate("el=>el.scrollLeft")
    page.mouse.move(710, 440)
    page.mouse.down()
    page.mouse.move(615, 440, steps=5)
    page.mouse.up()
    assert pane.evaluate("el=>el.scrollLeft") > left + 80
    expect(viewer.locator(".percent")).to_have_text("200%")
    viewer.locator(".fit").click()
    expect(viewer.locator(".percent")).to_have_text("100%")
    page.keyboard.press("Escape")
    expect(viewer).to_have_count(0)
    expect(get("#proof")).to_be_visible()
    assert get("#paper").evaluate("el=>el.scrollTop") == before
    assert check_proportions(target)[0] < 960
    shot("html-fit")
    get("#html .toc a").last.click()
    expect(get("#html .toc a").last).to_have_attribute("aria-current", "step")
    get("[data-format=markdown]").click()
    body = get("#html .readme-body")
    expect(body.locator("h2").first).to_have_text("准备工作")
    expect(body.locator("blockquote strong")).to_have_text(["提示", "注意", "警告", "成功"])
    expect(body.locator("img.cover")).to_be_visible()
    expect(body.locator("img.logo")).to_be_visible()
    md_img = '#html .readme-body img[data-number="1"]'
    assert check_proportions(md_img)[2:] == [960, 540]
    get("#detailsTitle").click()
    get("#designToggle").click()
    expect(body).to_be_visible()
    shot("readme-fit")
    page.set_viewport_size({"width": 1000, "height": 750})
    assert check_proportions(md_img)[0] < 500
    page.set_viewport_size({"width": 1440, "height": 940})
    expect(get("[data-format=source]")).to_have_count(0)
    get("[data-format=pdf]").click()
    first = get("#pdfPages img").first
    expect(first).to_be_visible(timeout=20000)
    first.evaluate("i=>i.decode()")
    assert first.evaluate("i=>i.naturalWidth>1000 && Math.abs(i.width/i.height-210/297)<.01")
    assert get("#pdfPages img").count() > 1
    shot("pdf-fit")
    last = get("#pdfPages img").last
    assert not last.get_attribute("src")
    last.scroll_into_view_if_needed()
    expect(last).to_have_attribute("src", re.compile(r"^pdf[.]"))
    last.evaluate("i=>i.decode()")
    assert last.evaluate("i=>i.naturalWidth>1000")
    page.reload()
    expect(get("#chapter")).to_have_value("准备工作")
    get("#designToggle").click()
    expect(get("#design")).to_be_visible()
    expect(get("#picture")).to_be_visible()
    expect(get("#proof")).to_be_hidden()
    get("#preview").click()
    expect(get("#html .manual.dark")).to_be_visible()
    expect(get("#html img.logo")).to_be_visible()
    expect(get("#design select[name=quality]")).to_have_value("85")
    get("#save").click()
    for value in ["markdown", "html"]:
        get(f"#formats input[value={value}]").uncheck()
    submit = get("#exportDialog [type=submit]")
    expect(submit).to_be_disabled()
    for value in ["markdown", "html", "pdf"]:
        get(f"#formats input[value={value}]").check()
    dest = root.resolve() / "测试 指南"
    dest.mkdir()
    picker = get("#chooseFolder")
    expect(get("#destination")).to_be_hidden()
    with patch("clickdoc.reviewer.delivery.choose_folder", side_effect=[dest, None]) as choose:
        for _ in range(2):
            with page.expect_response("**/folder") as response:
                picker.click()
            assert response.value.ok
            expect(picker).to_be_enabled()
            expect(picker.locator("strong")).to_have_text(dest.name)
            parent = picker.locator("small bdi")
            expect(parent).to_have_css("direction", "ltr")
            expect(parent).to_have_text(str(dest.parent) + os.sep)
            expect(picker).to_have_attribute("title", str(dest))
        assert choose.call_args.args[0] == dest
    assert not list(dest.iterdir())
    shot("export")
    submit.click()
    expect(get("#fileList button")).to_have_count(3, timeout=16000)
    shot("published")
    with (
        patch("clickdoc.reviewer.delivery.subprocess.Popen") as launch,
        patch("clickdoc.reviewer.delivery.os.startfile", create=True) as start,
    ):
        for selector in ["#fileList button", "#reveal"]:
            with page.expect_response("**/launch") as reply:
                get(selector).first.click()
            assert reply.value.ok
        assert launch.call_count + start.call_count == 2
        if launch.called:
            assert str(launch.call_args.args[0][-1]).startswith(str(dest))
        else:
            start.assert_called_with(str(dest))
    assert (dest / "guide.pdf").read_bytes().startswith(b"%PDF-")
    assert (dest / "assets/step_01.jpg").is_file()
    with Image.open(dest / "assets/step_01.jpg") as img:
        assert img.size == (960, 540)
    get("#exported [data-close]").click()
    page.context.set_offline(True)
    page.goto((dest / "guide.html").as_uri())
    expect(get(".toc a").first).to_have_attribute("aria-current", "step")
    shot("offline")
    get(".toc a").last.click()
    expect(get(".toc a").last).to_have_attribute("aria-current", "step")
    page.evaluate("window.scrollTo(0,0)")
    expect(get(".toc a").first).to_have_attribute("aria-current", "step")
    get("summary").first.click()
    expect(get(".toc a").first).to_be_hidden()
    assert page.evaluate(
        "Array.from(document.images).every(i=>i.src.startsWith('data:image/')&&i.naturalWidth>0)"
    )
    page.set_viewport_size({"width": 390, "height": 844})
    expect(get(".hint")).to_have_count(0)
    shot_button = get(".shot").first
    shot_button.scroll_into_view_if_needed()
    offset = page.evaluate("scrollY")
    shot_button.press("Enter")
    expect(get(".viewer")).to_be_visible()
    shot("offline-zoom")
    image = get(".viewer img")
    bounds = image.bounding_box()
    assert 350 < bounds["width"] < 390 and abs(bounds["height"] * 16 / 9 - bounds["width"]) < 1
    image.click(position={"x": 80, "y": 80})
    expect(get(".viewer .percent")).to_have_text("100%")
    assert get(".viewport").evaluate("el=>el.scrollLeft") > 50
    get(".viewer .minus").click()
    expect(get(".viewer .percent")).to_have_text("80%")
    get(".viewer .plus").click()
    expect(get(".viewer .percent")).to_have_text("100%")
    get(".viewer .dismiss").click()
    expect(get(".viewer")).to_have_count(0)
    assert abs(page.evaluate("scrollY") - offset) < 2
    shot_button.click()
    get(".viewport").click(position={"x": 12, "y": 8})
    expect(get(".viewer")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


def run(root, browser):
    raw = root / "example.png"
    Image.new("RGB", (1280, 720), "#bae3de").save(raw)
    cover = Image.new("RGB", (1440, 370), "#194c49")
    draw = ImageDraw.Draw(cover)
    for i in range(12):
        draw.ellipse((i * 128, -200, i * 128 + 300, 400), outline="#81d0b8", width=8)
    cover.save(root / "cover.png")
    Image.new("RGB", (120, 60), "#85d2b7").save(root / "logo.png")
    lib = Library(root / "library")
    pid = lib.create("快速上手 ClickDoc", [Capture(raw, 210, 125, 1, "ClickDoc")] * 4)
    page = browser.new_page(viewport={"width": 1440, "height": 940})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    with LibraryServer(lib) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            exercise(page, lib, pid, root, server.url)
            assert not errors, errors
        except Exception:
            print(errors)
            if os.getenv("CLICKDOC_SHOTS"):
                page.screenshot(path=os.environ["CLICKDOC_SHOTS"] + "/pubfail.png")
            raise
        finally:
            server.shutdown()
            lib.close()


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CLICKDOC_CHROMIUM"))
        try:
            run(Path(temp), browser)
            print("Presentation settings, chapters, export and offline navigation passed.")
        finally:
            browser.close()
