"""Test the menu-bar host's onboarding with an isolated synthetic permission state."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from clickdoc.desktop import Desktop
from clickdoc.projects import Library


def run(root, browser):
    desktop = Desktop(Library(root / "library"))
    desktop.shortcuts = {"record": "⌃⌥R"}
    state = {"accessibility": False, "screen": False}
    desktop.permissions = state.copy
    desktop.start()
    page = browser.new_page(viewport={"width": 1200, "height": 800})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    try:
        page.goto(desktop.server.url)
        panel = page.locator("#permissionsList")
        expect(panel).to_be_visible()
        if shots := os.getenv("CLICKDOC_SHOTS"):
            page.screenshot(path=str(Path(shots) / "desktop.png"))
        page.locator("[data-permission=screen]").click()
        assert desktop.events.get(timeout=2) == ("permission", "screen")
        # The permissions are already expanded on first launch. Every record
        # entry point must still give immediate, visible feedback.
        picker = page.locator("#sourcePicker[open]")
        access = picker.locator(".recordAccess")
        start = picker.locator("[type=submit]")
        cancel = picker.locator(".buttons button").first
        page.locator("#record").click()
        expect(access).to_be_visible()
        expect(start).to_be_disabled()
        expect(start).to_be_hidden()
        picker.locator(".recordName").fill("测试名称")
        picker.locator(".recordName").press("Enter")
        assert desktop.current is None
        picker.locator("[data-kind=accessibility]").click()
        assert desktop.events.get(timeout=2) == ("permission", "accessibility")
        state.update(accessibility=True)
        picker.locator(".checkAccess").click()
        expect(picker.locator("[data-kind=accessibility]")).to_be_disabled()
        expect(picker.locator("[data-kind=screen]")).to_be_enabled()
        if shots := os.getenv("CLICKDOC_SHOTS"):
            picker.screenshot(path=str(Path(shots) / "access.png"))
        state.update(screen=True)
        page.evaluate("window.dispatchEvent(new Event('focus'))")
        expect(access).to_be_hidden()
        expect(start).to_be_enabled()
        expect(start).to_be_visible()
        expect(picker.locator(".recordName")).to_have_value("测试名称")
        expect(page.locator("#desktopNote")).to_contain_text("⌃⌥R")
        expect(page.locator("[data-permission=screen]")).to_be_disabled()
        cancel.click()
        expect(page.locator("#sourcePicker")).to_have_count(0)
        state.update(screen=False)
        page.locator("#first").click()
        expect(access).to_be_visible()
        cancel.click()
        expect(page.locator("#sourcePicker")).to_have_count(0)
        page.goto(desktop.server.url + "#record")
        expect(access).to_be_visible()
        cancel.click()
        expect(page.locator("#sourcePicker")).to_have_count(0)
        state.update(screen=True)
        # A menu action can arrive on an existing library or open it from the editor.
        # Both consume the fragment once, so a reload must not reopen the sheet.
        for fresh in (False, True):
            if fresh:
                page.goto("about:blank")
            page.goto(desktop.server.url + "#record")
            expect(page.locator("#sourcePicker")).to_be_visible()
            expect(page).to_have_url(desktop.server.url)
            page.locator("#sourcePicker .buttons button").first.click()
            page.reload()
            expect(page.locator("#desktopNote")).to_contain_text("⌃⌥R")
            expect(page.locator("#sourcePicker")).to_have_count(0)
        pid = desktop.server.library.create("补录测试")
        state.update(accessibility=False)
        page.goto(desktop.server.url + "p/" + pid + "/")
        page.locator("#recordMore").click()
        expect(access).to_be_visible()
        expect(picker.locator("[data-kind=screen]")).to_be_disabled()
        picker.locator("[data-kind=accessibility]").click()
        assert desktop.events.get(timeout=2) == ("permission", "accessibility")
        cancel.click()
        assert desktop.current is None
        assert not errors, errors
    finally:
        page.close()
        desktop.close()


if __name__ == "__main__":
    with TemporaryDirectory() as temp, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CLICKDOC_CHROMIUM"))
        try:
            run(Path(temp), browser)
            print("Desktop permission and launch flows passed.")
        finally:
            browser.close()
