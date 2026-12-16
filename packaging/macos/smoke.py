"""Exercise the signed bundle with a disposable library, without recording the desktop."""

import json
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from PIL import Image

from clickdoc import mac_app
from clickdoc.desktop import Desktop
from clickdoc.exporter import Step, export_guide
from clickdoc.projects import Library
from clickdoc.publication import FORMATS, Publication
from clickdoc.recorder import Capture
from clickdoc.reviewer.picker import prepare_picker
from clickdoc.toolbar import MacControls


def check(runtime, root):
    # Load the dynamically resolved capture backends without starting listeners.
    from Foundation import NSBundle
    from mss import darwin
    from pynput import mouse

    assert mouse.Listener and darwin.MSS
    bundle = NSBundle.mainBundle()
    assert (
        bundle.objectForInfoDictionaryKey_("CFBundleShortVersionString")
        == version("clickdoc").split("rc")[0]
    )
    assert Path(bundle.bundlePath()).name == "ClickDoc.app"
    for field in ("CFBundleName", "CFBundleDisplayName"):
        assert bundle.objectForInfoDictionaryKey_(field) == "ClickDoc"
    assert bundle.objectForInfoDictionaryKey_("CFBundleExecutable") == "clickdoc"

    def get(route):
        with urlopen(runtime.server.url + route, timeout=5) as response:
            return response.read()

    assert b"data-desktop" in get("")
    assert b"desktopStatus" in get("library.js")
    assert len(json.loads(get("projects"))) == 2
    path = root / "example.png"
    Image.new("RGB", (900, 600), "white").save(path)
    capture = Capture(path, 450, 300, 1, "Example")
    pid = runtime.server.library.create("Example", [capture])
    assert b"<html" in get(f"p/{pid}/")
    steps = [Step(capture, "步骤 1")]
    settings = Publication(formats=tuple(FORMATS))
    output = root / "out"
    export_guide(output, "操作指南", steps, settings)
    for name in FORMATS.values():
        assert (output / name).stat().st_size > 50
    proof = runtime.server.delivery.pdf("操作指南", steps, settings)
    assert runtime.server.delivery.page(proof["pdf"], 1).startswith(b"\x89PNG")
    with prepare_picker() as worker:
        worker.communicate(b"", timeout=12)
        assert worker.returncode == 0
    bar = MacControls(lambda _: None)
    try:
        bar.update("00:01", 1, False)
        assert len(bar.bounds) == 4
    finally:
        bar.close()


def exercise(delegate, root, errors):
    """Drive the actual WKWebView, including a synthetic record/stop event."""
    from queue import Queue
    from time import monotonic, sleep

    runtime = delegate.runtime
    app = mac_app.a.NSApp

    def main_thread(fn):
        answers = Queue()

        def run():
            try:
                fn(answers.put)
            except Exception as exc:  # noqa: BLE001 - propagate failures from the UI test thread
                answers.put(exc)

        mac_app.a.NSOperationQueue.mainQueue().addOperationWithBlock_(run)
        result = answers.get(timeout=6)
        if isinstance(result, Exception):
            raise result
        return result

    def js(script):
        def run(send):
            def done(value, error):
                send(RuntimeError(str(error)) if error else value)

            delegate.project.view.evaluateJavaScript_completionHandler_(script, done)

        return main_thread(run)

    def wait(condition):
        deadline = monotonic() + 12
        while monotonic() < deadline:
            if condition() if callable(condition) else js("Boolean(" + condition + ")"):
                return
            sleep(0.1)
        raise RuntimeError(f"Window test timed out: {condition}")

    def expect_title(label):
        expected = "ClickDoc — " + label
        wait(
            lambda: main_thread(lambda send: send(delegate.project.window.title())) == expected
        )

    def finish_recording(seconds):
        overlay = delegate.countdown
        wait(
            lambda: main_thread(
                lambda send: send(
                    app.isHidden()
                    and overlay.panel.isVisible()
                    and overlay.digit.stringValue() == str(seconds)
                )
            )
        )
        assert main_thread(
            lambda send: send(
                overlay.panel.ignoresMouseEvents() and not overlay.panel.isKeyWindow()
            )
        )
        wait(lambda: runtime.current and "elapsed" in runtime.current.state)
        assert main_thread(lambda send: send(not overlay.panel.isVisible()))
        runtime.action("record")

    try:
        wait("document.querySelector('#desktopPanel:not([hidden])')")
        assert main_thread(lambda send: send(delegate.project.window.isVisible()))

        wait("document.querySelector('#firstRun:not([hidden])')")
        expect_title("我的项目")
        js("document.querySelector('#draftProjects').click()")
        expect_title("草稿")
        js("document.querySelector('#showGuide').click()")
        wait("document.querySelector('#usageGuide[open]')")
        expect_title("使用指南")
        assert js(
            "Array.from(document.querySelectorAll('#usageGuide .roundClose, #firstRun .roundClose'))"
            ".filter(b => b.offsetWidth === b.offsetHeight && b.offsetWidth === 32"
            " && getComputedStyle(b).borderRadius === '50%').length === 2"
        )
        js("document.querySelector('#usageGuide .guideHeading button').click()")
        wait("!document.querySelector('#usageGuide').open")
        expect_title("草稿")
        js("document.querySelector('#allProjects').click()")
        expect_title("我的项目")
        assert js("!document.querySelector('#firstRun').hidden")
        runtime.events.put(("action", "settings"))
        wait("document.querySelector('#preferences[open]')")
        expect_title("设置 · 通用")
        wait("document.querySelector('.brand img')?.naturalWidth === 256")
        assert js("document.querySelector('.prefNav').clientHeight > 300")
        js("document.querySelector('#preferences [data-page=capture]').click()")
        expect_title("设置 · 录制")
        assert js("!document.querySelector('[data-pref-view=capture]').hidden")
        js("document.querySelector('#preferences [name=debounce]').value='0.5'")
        js("document.querySelector('.prefSave').click()")
        wait("!document.querySelector('#preferences').open")
        assert runtime.preferences.values["debounce"] == 0.5
        runtime.events.put(("action", "about"))
        wait("document.querySelector('#preferences[open] #appVersion')")
        expect_title("关于 ClickDoc")
        expected = "版本 " + version("clickdoc").replace("rc", " RC")
        assert js("document.querySelector('#appVersion').textContent") == expected
        js("document.querySelector('.prefCancel').click()")

        def change_appearance(mode, native):
            js("document.querySelector('#appearanceToggle').click()")
            js(f"document.querySelector('#appearancePanel [data-mode={mode}]').click()")
            wait("document.querySelector('#appearancePanel').hidden")
            wait(
                lambda: main_thread(
                    lambda send: send(
                        (
                            delegate.project.window.appearance().name()
                            if delegate.project.window.appearance()
                            else None
                        )
                        == native
                    )
                )
            )
            assert js(f"document.documentElement.dataset.appearance === '{mode}'")

        change_appearance("dark", mac_app.a.NSAppearanceNameDarkAqua)
        change_appearance("light", mac_app.a.NSAppearanceNameAqua)
        change_appearance("system", None)
        js("document.querySelector('#showGuide').click()")
        js("document.querySelector('#usageGuide .primary').click()")
        assert js("!document.querySelector('#usageGuide').open")
        wait("document.querySelector('#sourcePicker[open] .accessList:not([hidden])')")
        expect_title("新建录制")
        assert js("document.querySelector('#sourcePicker [type=submit]').disabled")
        assert runtime.current is None
        runtime.permissions = lambda: {"screen": True, "accessibility": True}
        js("document.querySelector('#sourcePicker .checkAccess').click()")
        wait("document.querySelector('#sourcePicker[open] [type=submit]:enabled')")
        js("document.querySelector('#sourcePicker [type=submit]').click()")
        finish_recording(5)
        wait("document.querySelector('#base')?.naturalWidth === 900")
        expect_title("界面测试")
        assert main_thread(
            lambda send: send(not app.isHidden() and delegate.project.window.isVisible())
        )
        assert js("document.querySelector('#name').placeholder === 'Step 1'")
        assert js(
            "document.querySelector('button[data-view=full]').getAttribute('aria-pressed') === 'true'"
        )
        js("document.querySelector('#designToggle').click()")
        assert js(
            "document.querySelector('#proof').hidden && !document.querySelector('#design').hidden"
        )
        js("document.querySelector('#detailsTitle').click()")
        js("document.querySelector('#recordMore').click()")
        wait("document.querySelector('#sourcePicker[open] [type=submit]:enabled')")
        js("document.querySelector('#sourcePicker [type=submit]').click()")
        finish_recording(5)
        wait(
            "document.querySelectorAll('#list .item').length===2 && !document.querySelector('#undo').disabled"
        )
        js("document.querySelector('#undo').click()")
        wait("document.querySelectorAll('#list .item').length===1")
        js("document.querySelector('#preview').click()")
        expect_title("预览 · 界面测试")
        wait(
            "document.querySelector('#html').shadowRoot.querySelector('img[data-number]')?.naturalWidth > 0"
        )
        guide = "document.querySelector('#html').shadowRoot"
        js(guide + ".querySelector('.shot').click()")
        wait(guide + ".querySelector('.viewer[open] img')?.naturalWidth > 0")
        js(guide + ".querySelector('.viewer .percent').click()")
        js(guide + ".querySelector('.viewer .plus').click()")
        assert js(guide + ".querySelector('.viewer .percent').textContent === '125%'")
        js(guide + ".querySelector('.viewer .dismiss').click()")
        wait("!" + guide + ".querySelector('.viewer')")
        js("document.querySelector('[data-format=markdown]').click()")
        wait(
            "document.querySelector('#html').shadowRoot.querySelector('.readme-body img[data-number]')?.naturalWidth > 0"
        )
        js("document.querySelector('[data-format=pdf]').click()")
        wait("document.querySelector('#pdfPages img')?.naturalWidth > 0")
        js("document.querySelector('#save').click()")
        wait("document.querySelector('#exportDialog[open] [type=submit]:enabled')")
        expect_title("导出文档")
        js(
            "document.querySelector('#formats [value=pdf]').click();document.querySelector('#exportDialog [type=submit]').click()"
        )
        wait("document.querySelector('#exported[open]')")
        assert all((root / "ui-out" / name).is_file() for name in FORMATS.values())
        runtime.events.put(("action", "library"))
        wait("document.querySelector('#cards article')")
        expect_title("我的项目")

        def reopen(send):
            win = delegate.project.window
            win.performClose_(None)
            delegate.applicationShouldHandleReopen_hasVisibleWindows_(app, False)
            send(win.isVisible())

        assert main_thread(reopen)
        runtime.action("record")
        wait(lambda: main_thread(lambda send: send(delegate.countdown.panel.isVisible())))
        runtime.action("record")
        wait(
            lambda: (
                runtime.current is None
                and main_thread(
                    lambda send: send(
                        delegate.project.window.isVisible()
                        and not delegate.countdown.panel.isVisible()
                    )
                )
            )
        )
        assert len(runtime.server.library.summaries()) == 1
        runtime.action("record")
        finish_recording(3)
        wait("document.querySelector('#base')?.naturalWidth === 900")
        assert main_thread(lambda send: send(delegate.project.window.isVisible()))
        print("WKWebView recording, insert, undo, preview and export passed", flush=True)
    except Exception as exc:  # noqa: BLE001 - propagate failures from the UI test thread
        errors.append(exc)
    finally:
        runtime.events.put(("action", "quit"))


def smoke():
    import threading

    from clickdoc.reviewer.library import Recording

    app = mac_app.a.NSApplication.sharedApplication()
    app.setActivationPolicy_(mac_app.a.NSApplicationActivationPolicyRegular)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        runtime = Desktop(Library(root / "library"))
        delegate = mac_app.MenuDelegate.alloc().init()
        delegate.runtime = runtime
        runtime.permissions = lambda: {"screen": False, "accessibility": False}
        opened = []
        mac_app.open_url = lambda url: opened.append(url)

        # Use an isolated test process and synthetic data. Never start a listener.
        def simulate(job, lib, report):
            if not job.count_down(report):
                job.state = {"done": True}
                return
            path = root / "frame.png"
            Image.new("RGB", (900, 600), "#e0f3e8").save(path)
            captures = [Capture(path, 250, 280, 1, "Example")]
            job.state.update(elapsed="00:01", count=1, paused=False)
            if not job.stop.wait(15):
                job.state = {"done": True, "error": "Timeout"}
                return
            if job.pid:
                lib.insert(job.pid, captures, job.params["position"], job.params["revision"])
            else:
                job.pid = lib.create("界面测试", captures, output=root / "ui-out")
            job.state = {"done": True, "id": job.pid}

        Recording.run = simulate
        errors = []
        app.setDelegate_(delegate)
        worker = threading.Thread(target=exercise, args=(delegate, root, errors), daemon=True)
        worker.start()
        try:
            app.run()
            worker.join(timeout=2)
            if errors:
                raise errors[0]
            assert not opened and not worker.is_alive()
            check(runtime, root)
        finally:
            if getattr(delegate, "bindings", None):
                delegate.bindings.close()
            runtime.close()
    print("ClickDoc bundle smoke passed")
