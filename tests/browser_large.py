"""Scroll a synthetic project and check the retained preview budget."""

import os
import re
import tempfile
import threading
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from clickdoc.projects import Library
from clickdoc.recorder import Capture
from clickdoc.reviewer.library import LibraryServer


def exercise(page, server, raw, count):
    pid = server.library.create("大项目", [Capture(raw, 350, 300, 1, "test")] * count)
    page.goto(server.url + "p/" + pid + "/")
    expect(page.locator("#picture")).to_be_visible(timeout=20000)
    expect(page.locator(".item")).to_have_count(count)
    first = page.locator("#list img").first
    last = page.locator("#list img").last
    expect(first).to_have_attribute("src", re.compile("blob:"))
    page.locator("#list").evaluate("""async el=>{
        for(let y=0;y<el.scrollHeight;y+=el.clientHeight*.92){
          el.scrollTop=y;
          await new Promise(r=>setTimeout(r,105));
        }
        el.scrollTop=el.scrollHeight;
    }""")
    expect(last).to_have_attribute("src", re.compile("blob:"), timeout=15000)
    expect(first).not_to_have_attribute("src", re.compile("blob:"))
    live = page.locator("#list img[src]").count()
    assert 0 < live < 18
    assert page.evaluate("thumbnailBytes<=8*1024*1024")
    page.locator("#list").evaluate("el=>el.scrollTop=0")
    expect(first).to_have_attribute("src", re.compile("blob:"))
    print(count, "steps,", live, "live thumbnails at end")


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as tmp,
        LibraryServer(Library(Path(tmp) / "lib")) as server,
        sync_playwright() as pw,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        raw = Path(tmp) / "raw.png"
        Image.new("RGB", (1280, 800), "white").save(raw)
        browser = pw.chromium.launch(executable_path=os.getenv("CLICKDOC_CHROMIUM"))
        try:
            for count in (50, 100):
                page = browser.new_page(viewport={"width": 1380, "height": 850})
                exercise(page, server, raw, count)
                page.close()
        finally:
            browser.close()
            server.shutdown()
