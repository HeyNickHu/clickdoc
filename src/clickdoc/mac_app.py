"""Native macOS menu bar host for clickdoc. Imported only by the app bundle."""

import os
from concurrent.futures import Future, TimeoutError
from pathlib import Path
from queue import Empty

import AppKit as a
import ApplicationServices as ax
import objc
import Quartz

from .desktop import Desktop
from .mac_shortcuts import Shortcuts
from .mac_window import Countdown, ProjectWindow, install_menus
from .preferences import KEY_LABELS
from .projects import Library

PRIVACY = {"accessibility": "Privacy_Accessibility", "screen": "Privacy_ScreenCapture"}


def permissions():
    return {
        "accessibility": bool(ax.AXIsProcessTrusted()),
        "screen": bool(Quartz.CGPreflightScreenCaptureAccess()),
    }


def open_url(url):
    return a.NSWorkspace.sharedWorkspace().openURL_(a.NSURL.URLWithString_(url))


def alert(title, text, button="知道了"):
    a.NSApp.activateIgnoringOtherApps_(True)
    panel = a.NSAlert.alloc().init()
    panel.setMessageText_(title)
    panel.setInformativeText_(text)
    panel.addButtonWithTitle_(button)
    if button != "知道了":
        panel.addButtonWithTitle_("取消")
    return panel.runModal() == a.NSAlertFirstButtonReturn


def status_icon(recording=False):
    image = a.NSImage.alloc().initWithSize_((20, 20))
    image.lockFocus()
    color = a.NSColor.systemRedColor() if recording else a.NSColor.blackColor()
    color.set()
    ring = a.NSBezierPath.bezierPathWithOvalInRect_(((1.7, 3.3), (15, 15)))
    ring.setLineWidth_(1.7)
    ring.stroke()
    a.NSBezierPath.bezierPathWithOvalInRect_(((5.8, 7.4), (6.8, 6.8))).fill()
    if not recording:
        arrow = a.NSBezierPath.bezierPath()
        arrow.moveToPoint_((10.8, 9.2))
        for pt in ((19.6, 6.5), (16, 5.1), (19.1, 1.9), (17.4, 0.3), (14.3, 3.5), (13, 0)):
            arrow.lineToPoint_(pt)
        arrow.closePath()
        a.NSGraphicsContext.saveGraphicsState()
        a.NSGraphicsContext.currentContext().setCompositingOperation_(
            a.NSCompositingOperationClear
        )
        arrow.setLineWidth_(2.8)
        arrow.stroke()
        a.NSGraphicsContext.restoreGraphicsState()
        arrow.fill()
    image.unlockFocus()
    image.setTemplate_(not recording)
    return image


class MenuDelegate(a.NSObject):
    def applicationDidFinishLaunching_(self, notification):
        self.runtime.start()
        install_menus(self)
        self.project = ProjectWindow.alloc().init()
        self.project.setup(self.runtime)
        self.countdown = Countdown()
        self.hidden_job = None
        self.icons = (
            status_icon(),
            status_icon(True),
            a.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
                "pause.circle.fill", "已暂停"
            ),
            a.NSImage.imageWithSystemSymbolName_accessibilityDescription_("clock", "倒计时"),
        )
        self.status = a.NSStatusBar.systemStatusBar().statusItemWithLength_(
            a.NSVariableStatusItemLength
        )
        self.status.setVisible_(True)
        button = self.status.button()
        button.setToolTip_("clickdoc · 录制操作指南")
        button.setImagePosition_(a.NSImageLeading)
        self.menu = a.NSMenu.alloc().init()
        self.menu.setAutoenablesItems_(False)
        self.menu.setDelegate_(self)
        self.status.setMenu_(self.menu)
        self.items = {}
        for name, title, symbol in [
            ("info", "clickdoc", None),
            (None, None, None),
            ("record", "开始录制", "record.circle"),
            ("choose", "选择窗口或区域…", "viewfinder"),
            ("pause", "暂停录制", "pause.circle"),
            ("undo", "撤销上一步", "arrow.uturn.backward"),
            (None, None, None),
            ("library", "我的项目", "square.grid.2x2"),
            ("shortcuts", "全局快捷键", None),
            ("privacy", "录制权限…", "lock.shield"),
            ("settings", "设置…", "gearshape"),
            ("about", "关于 clickdoc", "info.circle"),
            (None, None, None),
            ("restart", "重新启动", "arrow.clockwise"),
            ("quit", "退出 clickdoc", "power"),
        ]:
            if name is None:
                self.menu.addItem_(a.NSMenuItem.separatorItem())
                continue
            item = a.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                title, "selectItem:", ""
            )
            item.setTarget_(self)
            item.setRepresentedObject_(name)
            if symbol:
                item.setImage_(
                    a.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol, None)
                )
            self.menu.addItem_(item)
            self.items[name] = item
        self.items["info"].setEnabled_(False)
        prefs = self.runtime.preferences
        if not prefs.path.exists():
            prefs.values["enabled"] = not a.NSUserDefaults.standardUserDefaults().boolForKey_(
                "DisableShortcuts"
            )
        self.enabled = prefs.values["enabled"]
        self.runtime.configure = self.request_preferences
        self.bindings = None
        try:
            self.bindings = Shortcuts(lambda name: self.runtime.events.put(("action", name)))
            self.bindings.keys = prefs.values["keys"]
        except (OSError, RuntimeError, AttributeError):
            pass
        self.last_state = None
        self.last_binding = None
        self.stopping = False
        self.relaunch = False
        self.sync()
        self.timer = a.NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(
            0.15, self, "tick:", None, True
        )
        a.NSRunLoop.mainRunLoop().addTimer_forMode_(self.timer, a.NSRunLoopCommonModes)
        self.show("")

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
        if hasattr(self, "project") and not self.runtime.current:
            self.project.restore()
        return False

    def showLibrary_(self, sender):
        self.show("")

    def showSettings_(self, sender):
        self.handle("settings")

    def showAbout_(self, sender):
        self.handle("about")

    def showUpdates_(self, sender):
        self.handle("updates")

    @objc.python_method
    def request_preferences(self, values):
        # HTTP workers must not register Carbon shortcuts on their own threads.
        result = Future()
        self.runtime.events.put(("configure", (values, result)))
        try:
            result.result(timeout=4)
        except TimeoutError as exc:
            if result.cancel():
                raise ValueError("应用正忙，请稍后重试") from exc
            result.result()

    @objc.python_method
    def apply_preferences(self, values):
        old = self.runtime.preferences.values
        changed = old["keys"] != values["keys"] or self.enabled != values["enabled"]
        if self.runtime.current:
            raise ValueError("请结束录制后再修改设置")
        if changed and values["enabled"] and not self.bindings:
            raise ValueError("无法注册系统快捷键")
        try:
            if changed and self.bindings:
                self.bindings.configure(values["keys"], values["enabled"])
            self.runtime.preferences.save(values)
        except (ValueError, OSError):
            if changed and self.bindings:
                self.bindings.sync(False, False)
                self.bindings.keys = old["keys"]
                self.bindings.sync(self.enabled, False)
            raise
        self.enabled = values["enabled"]
        self.last_state = self.last_binding = None
        self.sync()

    def applicationShouldTerminateAfterLastWindowClosed_(self, app):
        return False

    def applicationShouldTerminate_(self, app):
        # System Settings needs the result of its own quit request to relaunch us.
        # Cancelling here and stopping the run loop separately loses that request.
        if getattr(self, "stopping", False) or not hasattr(self, "project"):
            return a.NSTerminateNow
        if not self.confirm_exit():
            return a.NSTerminateCancel
        if not self.project.is_editing():
            return a.NSTerminateNow
        self.project.after_save(
            lambda: app.replyToApplicationShouldTerminate_(True),
            on_failure=lambda: app.replyToApplicationShouldTerminate_(False),
        )
        return a.NSTerminateLater

    @objc.python_method
    def confirm_exit(self):
        return not self.runtime.current or alert(
            "正在录制", "退出前将停止录制并保存已完成的步骤。", "保存并退出"
        )

    def menuWillOpen_(self, menu):
        self.sync()

    @objc.python_method
    def show(self, suffix):
        if not self.runtime.current:
            self.project.after_save(lambda: self.project.navigate(suffix))

    @objc.python_method
    def sync(self):
        job = self.runtime.current
        if job and self.hidden_job != job.key:
            self.hidden_job = job.key
            a.NSApp.hide_(None)
        state = job.state if job else {}
        active = bool(job and "elapsed" in state)
        ending = bool(job and (job.stop.is_set() or state.get("finishing")))
        self.countdown.sync(None if ending else job)
        paused = bool(state.get("paused"))
        if self.last_binding != (self.enabled, active):
            self.last_binding = self.enabled, active
            if self.bindings:
                self.bindings.sync(self.enabled, active)
            self.runtime.shortcuts = (
                {n: self.bindings.keys[n] for n in self.bindings.registrations}
                if self.bindings
                else {}
            )
        keys = self.runtime.shortcuts
        title = ""
        if ending:
            title = " 正在保存…"
        elif active:
            title = f" {'Ⅱ ' if paused else ''}{state['elapsed']} · {state['count']} 步"
        elif job:
            title = f" {state.get('countdown', '…')}"
        signature = (title, active, paused, ending, self.enabled)
        if signature == self.last_state:
            return
        self.last_state = signature
        button = self.status.button()
        icon = 0
        status = "就绪"
        if ending:
            status = "正在保存"
        elif active:
            icon = 2 if paused else 1
            status = "已暂停" if paused else "正在录制"
        elif job:
            icon, status = 3, "准备录制"
        button.setImage_(self.icons[icon])
        button.setTitle_(title)
        summary = "clickdoc   ·   " + status + (title if active and not ending else "")
        self.items["info"].setTitle_(summary)
        button.setToolTip_(summary)
        items = self.items
        for name, label in (
            ("record", "结束并编辑" if active else "取消倒计时" if job else "开始录制"),
            ("pause", "继续录制" if paused else "暂停录制"),
            ("undo", "撤销上一步"),
        ):
            items[name].setTitle_(label + ("      " + keys[name] if name in keys else ""))
            items[name].setEnabled_(
                not ending and (name != "undo" or state.get("count", 0) > 0)
            )
        for name in ("pause", "undo"):
            items[name].setHidden_(not active)
        for name in (
            "library",
            "choose",
            "restart",
            "privacy",
            "settings",
            "about",
            "shortcuts",
        ):
            items[name].setEnabled_(job is None)
        items["shortcuts"].setState_(int(self.enabled))
        conflict = self.enabled and len(keys) < (3 if active else 1)
        items["shortcuts"].setTitle_("全局快捷键（部分不可用）" if conflict else "全局快捷键")
        items["record"].setImage_(
            a.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
                "stop.circle" if job else "record.circle", None
            )
        )
        items["pause"].setImage_(
            a.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
                "play.circle" if paused else "pause.circle", None
            )
        )

    def selectItem_(self, item):
        self.runtime.events.put(("action", str(item.representedObject())))

    @objc.python_method
    def handle(self, name):
        if name in ("quit", "restart"):
            if not self.confirm_exit():
                return

            def shutdown():
                self.relaunch = name == "restart"
                self.stopping = True
                self.runtime.request_close()

            self.project.after_save(shutdown)
        elif name == "shortcuts":
            self.apply_preferences(
                {**self.runtime.preferences.values, "enabled": not self.enabled}
            )
        elif name in ("settings", "updates", "about"):
            if not self.runtime.current:
                self.project.restore()
                self.project.view.evaluateJavaScript_completionHandler_(
                    f"window.showPreferences?.('{name}')", None
                )
        elif name in ("library", "choose", "privacy"):
            self.show({"library": "", "choose": "#record", "privacy": "#permissions"}[name])
        elif name in KEY_LABELS:
            if (
                name == "record"
                and not self.runtime.current
                and not all(permissions().values())
            ):
                self.show("#record")
                return
            self.runtime.action(name)

    def tick_(self, timer):
        if self.stopping:
            self.countdown.sync(None)
            if not self.runtime.worker.is_alive():
                self.timer.invalidate()
                a.NSApp.stop_(None)
                # stop: takes effect after the current event. A timer can fire
                # while the accessory app is still waiting for the next event.
                wake = a.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                    a.NSApplicationDefined, (0, 0), 0, 0, 0, None, 0, 0, 0
                )
                a.NSApp.postEvent_atStart_(wake, True)
            return
        try:
            kind, value = self.runtime.events.get_nowait()
        except Empty:
            self.sync()
            return
        try:
            if kind == "action":
                self.handle(value)
            elif kind == "external":
                open_url(value)
            elif kind == "configure":
                values, future = value
                if future.set_running_or_notify_cancel():
                    try:
                        self.apply_preferences(values)
                    except Exception as exc:  # noqa: BLE001 - relay all errors to the waiting worker
                        future.set_exception(exc)
                    else:
                        future.set_result(None)
            elif kind == "edit":
                self.show(f"p/{value}/")
            elif kind == "restore":
                if not self.runtime.current:
                    self.project.restore()
            elif kind == "appearance":
                self.project.set_appearance(value)
            elif kind == "backup":
                self.project.save_backup(*value)
            elif kind == "warning":
                alert("clickdoc", value)
            elif kind == "permission":
                if value == "accessibility" and not ax.AXIsProcessTrusted():
                    ax.AXIsProcessTrustedWithOptions({ax.kAXTrustedCheckOptionPrompt: True})
                elif value == "screen" and not Quartz.CGPreflightScreenCaptureAccess():
                    Quartz.CGRequestScreenCaptureAccess()
                open_url(
                    "x-apple.systempreferences:com.apple.preference.security?" + PRIVACY[value]
                )
            elif kind == "error":
                self.countdown.sync(None)
                self.project.restore()
                alert("录制提示", value)
        except (RuntimeError, OSError, ValueError) as exc:
            alert("无法完成操作", str(exc))
        self.sync()

    def applicationWillTerminate_(self, notification):
        self.runtime.close()


def main():
    os.chdir(Path.home())
    app = a.NSApplication.sharedApplication()
    app.setActivationPolicy_(a.NSApplicationActivationPolicyRegular)
    delegate = MenuDelegate.alloc().init()
    try:
        delegate.runtime = Desktop(Library())
    except (OSError, ValueError) as exc:
        alert("无法打开本地项目库", str(exc))
        return
    delegate.runtime.permissions = permissions
    app.setDelegate_(delegate)
    try:
        app.run()
    finally:
        if getattr(delegate, "bindings", None):
            delegate.bindings.close()
        delegate.runtime.close()
    if getattr(delegate, "relaunch", False):
        import subprocess

        bundle = a.NSBundle.mainBundle().bundlePath()
        # LaunchServices rejects a second instance until this one has quit.
        subprocess.Popen(
            [
                "/bin/sh",
                "-c",
                'while kill -0 "$1" 2>/dev/null; do sleep 0.1; done; exec /usr/bin/open "$2"',
                "clickdoc-restart",
                str(os.getpid()),
                bundle,
            ],
            start_new_session=True,
        )
