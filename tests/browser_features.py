"""Exercise layers, group edits, batch masks and project controls with synthetic images."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from clickdoc.projects import Library, text_step
from clickdoc.recorder import Capture
from clickdoc.reviewer.library import LibraryServer


def seed(lib, root):
    captures = []
    for i, size in enumerate([(640, 400), (320, 200), (480, 270)]):
        path = root / f"{i}.png"
        Image.new("RGB", size, "#d8eae9").save(path)
        captures.append(Capture(path, 50, 50, 1, "示例窗口"))
    pid = lib.create("演示 10", captures)
    draft = lib.read(pid)["draft"]
    steps = draft["doc"]["steps"]
    steps[0]["edits"]["marks"] = [
        {"kind": "rect", "points": [100, 100, 200, 160], "listNo": 1},
        {"kind": "ellipse", "points": [285, 100, 355, 160], "listNo": 1},
        {"kind": "text", "points": [200, 240], "text": "示例", "listNo": 1},
        {"kind": "mask", "points": [401, 201, 501, 301], "listNo": 1},
    ]
    steps[1]["edits"]["crop"] = [10, 10, 305, 190]
    steps.insert(1, text_step(4))
    draft["revision"] = 2
    lib.save(pid, draft, 1)
    lib.create("演示 2")
    return pid


def exercise(page, lib, url, pid, root):
    get = page.locator
    page.set_default_timeout(4000)

    def ready():
        expect(get("#picture")).to_be_visible()
        expect(get("#base")).not_to_have_attribute("aria-busy", "true")

    def saved():
        expect(get("#draftStatus")).to_have_text("已保存到本地")
        return lib.read(pid)["draft"]["doc"]["steps"]

    def command(name):
        get("#contextMenu").get_by_role("menuitem", name=name, exact=True).click()

    def layer(kind, action):
        row = get("#ringRow" if kind == "ring" else f'#marks [data-kind="{kind}"]')
        if action in ("置顶", "置底"):
            row.locator(".layerMenu").click()
            expect(get("#contextMenu button")).to_have_text(["置顶", "置底"])
            assert get("#contextMenu").bounding_box()["width"] < 100
            if os.getenv("CLICKDOC_SHOTS"):
                get("#properties").screenshot(
                    path=os.environ["CLICKDOC_SHOTS"] + "/layer-menu.png"
                )
            command(action)
        else:
            row.get_by_role("button", name=action + " ·").click()
            expect(get("#contextMenu")).to_be_hidden()

    def drag(x, y, u, v):
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(u, v, steps=4)
        page.mouse.up()

    def draw(x, y, u, v):
        box = get("#overlay").bounding_box()
        assert box["width"] == 640
        drag(box["x"] + x, box["y"] + y, box["x"] + u, box["y"] + v)

    page.set_viewport_size({"width": 390, "height": 815})
    page.goto(url)
    expect(get("#sort")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.set_viewport_size({"width": 1440, "height": 950})
    titles = get("#cards h2")
    expect(titles).to_have_text(["演示 2", "演示 10"])
    for sort, first in [("oldest", "演示 10"), ("asc", "演示 2"), ("desc", "演示 10")]:
        get("#sort").select_option(sort)
        expect(titles.first).to_have_text(first)
    get(".more").first.click()
    get(".duplicate").first.click()
    expect(get("#projectDialog input")).to_have_value("演示 10 副本")
    get("#projectDialog [type=submit]").click()
    ready()
    expect(get("#title")).to_have_value("演示 10 副本")
    page.goto(url + "p/" + pid + "/")
    ready()
    expect(get("#order, #transfer, #copyMark, #pasteMark, #dimensions")).to_have_count(0)
    expect(get("#layers .layerEye")).to_have_count(5)
    expect(get("#layers .layerLock")).to_have_count(5)
    remove = get("#layers .mark button.roundClose")
    expect(remove).to_have_count(5)
    assert remove.evaluate_all(
        """buttons => buttons.every(b => b.offsetWidth === 26 && b.offsetHeight === 26
            && getComputedStyle(b).borderRadius === '50%')"""
    )
    for side, id, dx in [("left", "rail", 40), ("right", "properties", -40)]:
        target = get("#" + id)
        w = target.bounding_box()["width"]
        rect = get(".divider." + side).bounding_box()
        drag(rect["x"] + 4, 220, rect["x"] + 4 + dx, 220)
        expect(target).to_have_css("width", f"{w + 40:g}px")
        toggle = get(".fold." + side)
        toggle.click()
        expect(target).to_be_hidden()
        toggle.click()
        expect(target).to_have_css("width", f"{w + 40:g}px")
        get(".divider." + side).dblclick(position={"x": 4, "y": 120})
    page.set_viewport_size({"width": 820, "height": 780})
    expect(get(".fold.right")).to_be_visible()
    for selector in ["#tools", "#details", "#layers"]:
        assert get(selector).evaluate("el=>el.scrollWidth-el.clientWidth") <= 10, selector
    page.set_viewport_size({"width": 390, "height": 810})
    expect(get(".fold.right")).to_be_hidden()
    expect(get("#properties")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.set_viewport_size({"width": 1440, "height": 950})
    # Context actions must target the clicked step, including inactive notes.
    items = get(".item")
    items.nth(1).click(button="right")
    assert get("#contextMenu").bounding_box()["width"] < 140
    if os.getenv("CLICKDOC_SHOTS"):
        get("#contextMenu").screenshot(path=os.environ["CLICKDOC_SHOTS"] + "/step-menu.png")
    command("复制步骤")
    expect(items).to_have_count(5)
    items.nth(2).click(button="right")
    command("移到末尾")
    expect(items.last).to_have_attribute("aria-current", "step")
    items.last.click(button="right")
    command("删除步骤")
    expect(items).to_have_count(4)
    items.first.click(button="right")
    command("在下方插入")
    expect(get("#positionChoice")).to_have_value("1")
    page.keyboard.press("Escape")
    ready()
    items.first.click(button="right")
    with page.expect_file_chooser():
        command("替换截图")
    layer("rect", "置顶")
    assert saved()[0]["edits"]["marks"][-1]["kind"] == "rect"
    layer("ring", "置底")
    assert saved()[0]["edits"]["ringIndex"] == 0
    layer("ring", "锁定图层")
    expect(get("#ringSize")).to_be_disabled()
    expect(get("#toggleRing")).to_be_disabled()
    expect(get("#ringRow .layerMenu")).to_be_disabled()
    layer("ring", "隐藏图层")
    layer("ring", "解锁图层")
    expect(get("#ringSize")).to_be_disabled()
    layer("ring", "显示图层")
    expect(get("#ringSize")).to_be_enabled()
    layer("text", "隐藏图层")
    expect(get("#textLayer textarea")).to_have_count(0)
    layer("ellipse", "锁定图层")
    draw(320, 120, 360, 135)
    layer("mask", "仅在画布隐藏")
    ready()
    draw(5, 5, 603, 350)
    expect(get(".mark.multi")).to_have_count(2)
    page.keyboard.press("Escape")
    layer("text", "显示图层")
    layer("ellipse", "解锁图层")
    layer("mask", "显示图层")
    ready()
    draw(5, 5, 603, 350)
    expect(get(".mark.multi")).to_have_count(5)
    draw(140, 120, 160, 140)
    ready()
    moved = saved()[0]
    assert moved["point"] == [70, 70]
    assert {m["kind"]: m["points"][:2] for m in moved["edits"]["marks"]} == {
        "rect": [120, 120],
        "ellipse": [305, 120],
        "mask": [421, 221],
        "text": [220, 260],
    }
    get("#undo").click()
    ready()
    draw(85, 78, 380, 184)
    expect(get(".mark.multi")).to_have_count(2)
    draw(145, 123, 165, 153)

    def points():
        return {m["kind"]: m["points"] for m in saved()[0]["edits"]["marks"]}

    assert points()["rect"] == [120, 130, 220, 190]
    assert points()["ellipse"] == [305, 130, 375, 190]
    page.keyboard.press("Shift+ArrowRight")
    assert points()["ellipse"][0] == 315
    page.keyboard.press("Delete")
    expect(get("#marks .mark")).to_have_count(2)
    get("#undo").click()
    expect(get("#marks .mark")).to_have_count(4)
    get("#overlay").click(position={"x": 148, "y": 150})
    get("#overlay").click(position={"x": 333, "y": 140}, modifiers=["Shift"])
    expect(get(".mark.multi")).to_have_count(2)
    get("#ringRow .locate").click(modifiers=["Shift"])
    expect(get(".mark.multi")).to_have_count(3)
    draw(148, 150, 10, 20)
    assert points()["rect"][:2] == [80, 80] and saved()[0]["point"] == [0, 0]
    get("#undo").click()
    layer("mask", "仅在画布隐藏")
    for _ in range(2):
        get("#batchMask").click()
        expect(get("#maskTargets label")).to_have_count(2)
        get("#allTargets").check()
        get("#maskDialog [type=submit]").click()
        steps = saved()
        assert steps[2]["edits"]["marks"] == [
            {"kind": "mask", "listNo": 1, "points": [200, 100, 251, 151]}
        ]
    get("#undo").click()
    assert not saved()[2]["edits"]["marks"]
    get("#redo").click()
    saved()
    page.reload()
    ready()
    expect(get(".mutedLayer")).to_have_count(1)
    dest = lib.export(pid, root / "export")
    for i, xy in [(1, (450, 250)), (3, (210, 110)), (4, (330, 170))]:
        with Image.open(dest / "assets" / f"step_{i:02}.png") as png:
            assert png.getpixel(xy) == (23, 28, 27)
    if os.getenv("CLICKDOC_SHOTS"):
        page.screenshot(path=os.environ["CLICKDOC_SHOTS"] + "/layers.png")


def run(root, browser):
    lib = Library(root / "lib")
    pid = seed(lib, root)
    page = browser.new_page(viewport={"width": 1440, "height": 950})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
    with LibraryServer(lib) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            exercise(page, lib, server.url, pid, root)
            assert not errors, errors
        except Exception:
            print(errors)
            if os.getenv("CLICKDOC_SHOTS"):
                page.screenshot(path=os.environ["CLICKDOC_SHOTS"] + "/issues.png")
            raise
        finally:
            server.shutdown()
            lib.close()


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        driver = pw.chromium.launch(executable_path=os.getenv("CLICKDOC_CHROMIUM"))
        try:
            run(Path(temp), driver)
            print("Workspace controls, layers, group transforms and masks passed.")
        finally:
            driver.close()
