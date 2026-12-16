"""Verify desktop preferences, onboarding and recovery with no external requests."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from clickdoc.desktop import Desktop
from clickdoc.projects import Library
from clickdoc.recovery import atomic_json


def run(root, browser):
    library = Library(root)
    pid = library.create("上次编辑的指南")
    atomic_json(root / "editor-session.json", pid)
    host = Desktop(library)
    host.permissions = lambda: {"screen": True, "accessibility": True}
    host.start()
    page = browser.new_page(viewport={"width": 1140, "height": 760})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.set_default_timeout(4000)

    def shot(name):
        if folder := os.getenv("CLICKDOC_SHOTS"):
            page.screenshot(path=str(Path(folder) / (name + ".png")), animations="disabled")

    def check_close(label):
        button = page.get_by_role("button", name=label, exact=True)
        button.hover()
        expect(button).to_have_css("border-radius", "50%")
        assert button.evaluate("b => b.offsetWidth === 32 && b.offsetHeight === 32")

    try:
        page.goto(host.server.url)
        el = page.locator
        expect(el("#firstRun")).to_be_visible()
        expect(el("#resumeWork")).to_contain_text("上次编辑的指南")
        for section, name in (
            ("draftProjects", "草稿"),
            ("publishedProjects", "已导出"),
            ("trash", "回收站"),
            ("allProjects", "我的项目"),
        ):
            el("#" + section).click()
            expect(page).to_have_title("ClickDoc — " + name)
        shot("welcome")
        check_close("关闭恢复提示")
        check_close("关闭欢迎提示")
        guide = page.get_by_role("dialog", name="使用指南")
        el("#showGuide").click()
        expect(guide).to_be_visible()
        expect(page).to_have_title("ClickDoc — 使用指南")
        expect(guide.locator("li")).to_have_count(3)
        check_close("关闭使用指南")
        shot("guide")
        page.keyboard.press("Escape")
        expect(guide).to_be_hidden()
        expect(page).to_have_title("ClickDoc — 我的项目")
        expect(el("#firstRun")).to_be_visible()
        el("#firstRun .hideIntro").click()
        el("#showGuide").click()
        guide.get_by_role("button", name="关闭使用指南").click()
        expect(guide).to_be_hidden()
        expect(el("#firstRun")).to_be_hidden()
        el("#showGuide").click()
        guide.get_by_role("button", name="录制设置").click()
        expect(guide).to_be_hidden()
        expect(el('[data-pref-view="capture"]')).to_be_visible()
        expect(page).to_have_title("ClickDoc — 设置 · 录制")
        el(".prefCancel").click()
        el("#showPrefs").click()
        dialog = el("#preferences")
        expect(dialog).to_be_visible()
        shot("general")
        el("[data-tone-choice=dark]").click()
        expect(el("html")).to_have_attribute("data-appearance", "dark")
        el("[data-page=capture]").click()
        el("[name=countdown]").select_option("8")
        el("[name=autoTitle]").check()
        shot("capture")
        el("[data-page=marks]").click()
        el("[name=ring]").select_option("150")
        el("[name=color]").nth(1).check()
        shot("marks")
        el("[data-page=export]").click()
        el("[name=formats][value=pdf]").check()
        el("[data-page=keys]").click()
        expect(page).to_have_title("ClickDoc — 设置 · 快捷键")
        el("[name=pauseletter]").select_option("R")
        el(".prefSave").click()
        expect(el("#preferences [role=alert]")).to_contain_text("重复")
        shot("conflict")
        el("[name=pauseletter]").select_option("J")
        el(".prefSave").click()
        expect(dialog).to_be_hidden()
        assert host.preferences.values["keys"]["pause"] == "⌃⌥J"
        page.reload()
        expect(el("#resumeWork")).to_be_visible()
        expect(el("#firstRun")).to_be_hidden()
        el("#showGuide").click()
        expect(guide).to_be_visible()
        check_close("关闭使用指南")
        shot("guide-dark")
        guide.get_by_role("button", name="新建录制").click()
        expect(guide).to_be_hidden()
        expect(el(".sourceHint")).to_contain_text("8 秒")
        expect(el("#autoTitle")).to_be_checked()
        page.keyboard.press("Escape")
        el("#showPrefs").click()
        el("[data-page=about]").click()
        page.route(
            "**/updates", lambda route: route.fulfill(json={"newer": True, "tag": "v0.6.0"})
        )
        el("#checkVersion").click()
        expect(el("[data-site=releases]")).to_be_visible()
        shot("about")
        el(".prefCancel").click()
        el("#resumeWork a").click()
        expect(el("#home")).to_be_visible()
        expect(page).to_have_title("ClickDoc — 上次编辑的指南")
        el("#title").fill("导出测试")
        expect(page).to_have_title("ClickDoc — 导出测试")
        page.evaluate("window.showPreferences()")
        expect(dialog).to_be_visible()
        expect(page).to_have_title("ClickDoc — 设置 · 通用")
        el("[data-page=marks]").click()
        expect(el("[name=ring]")).to_have_value("150")
        el(".prefSave").click()
        expect(dialog).to_be_hidden()
        expect(page).to_have_title("ClickDoc — 导出测试")
        page.goto(host.server.url + "#record")
        expect(el("#sourcePicker")).to_be_visible()
        expect(page).to_have_title("ClickDoc — 新建录制")
        page.keyboard.press("Escape")
        expect(page).to_have_title("ClickDoc — 我的项目")
        assert not errors, errors
    finally:
        page.close()
        host.close()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CLICKDOC_CHROMIUM"))
        try:
            run(Path(tmp), browser)
            print("Desktop settings passed")
        finally:
            browser.close()
