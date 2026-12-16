"""The single project window, hosted by the macOS app's main thread."""

import re

import AppKit as a
import objc
import WebKit as wk

from .projects import PROJECT_ID


def install_menus(target):
    """Give WebKit a normal responder chain for editing and window shortcuts."""
    main = a.NSMenu.alloc().init()
    for name, commands in (
        (
            "ClickDoc",
            [
                ("关于 ClickDoc", "showAbout:", ""),
                ("检查更新…", "showUpdates:", ""),
                None,
                ("设置…", "showSettings:", ","),
                None,
                ("隐藏 ClickDoc", "hide:", "h"),
                ("显示全部", "unhideAllApplications:", ""),
                None,
                ("退出 ClickDoc", "terminate:", "q"),
            ],
        ),
        ("文件", [("我的项目", "showLibrary:", "1"), ("关闭窗口", "performClose:", "w")]),
        (
            "编辑",
            [
                ("撤销", "undo:", "z"),
                ("重做", "redo:", "Z"),
                None,
                ("剪切", "cut:", "x"),
                ("复制", "copy:", "c"),
                ("粘贴", "paste:", "v"),
                ("全选", "selectAll:", "a"),
            ],
        ),
        (
            "窗口",
            [
                ("最小化", "performMiniaturize:", "m"),
                ("缩放", "performZoom:", ""),
                ("进入全屏幕", "toggleFullScreen:", "f"),
            ],
        ),
    ):
        menu = a.NSMenu.alloc().initWithTitle_(name)
        root = main.addItemWithTitle_action_keyEquivalent_(name, None, "")
        root.setSubmenu_(menu)
        for entry in commands:
            if entry is None:
                menu.addItem_(a.NSMenuItem.separatorItem())
                continue
            item = menu.addItemWithTitle_action_keyEquivalent_(*entry)
            if entry[1] in ("showLibrary:", "showSettings:", "showAbout:", "showUpdates:"):
                item.setTarget_(target)
            if entry[1] == "toggleFullScreen:":
                item.setKeyEquivalentModifierMask_(
                    a.NSEventModifierFlagCommand | a.NSEventModifierFlagControl
                )
        if name == "窗口":
            a.NSApp.setWindowsMenu_(menu)
    a.NSApp.setMainMenu_(main)


class Countdown:
    """A click-through HUD that stays visible when the host hides its editor."""

    def __init__(self):
        self.job = self.remaining = None
        self.panel = panel = a.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            ((0, 0), (272, 88)),
            a.NSWindowStyleMaskNonactivatingPanel,
            a.NSBackingStoreBuffered,
            False,
        )
        panel.setCanHide_(False)
        panel.setHidesOnDeactivate_(False)
        panel.setIgnoresMouseEvents_(True)
        panel.setLevel_(a.NSStatusWindowLevel + 1)
        panel.setCollectionBehavior_(
            a.NSWindowCollectionBehaviorCanJoinAllSpaces
            | a.NSWindowCollectionBehaviorFullScreenAuxiliary
        )
        panel.setSharingType_(a.NSWindowSharingNone)
        panel.setOpaque_(False)
        panel.setBackgroundColor_(a.NSColor.clearColor())
        view = panel.contentView()
        view.setWantsLayer_(True)
        view.layer().setCornerRadius_(18)
        color = a.NSColor.colorWithSRGBRed_green_blue_alpha_
        view.layer().setBackgroundColor_(color(0.105, 0.109, 0.13, 0.97).CGColor())
        blue = color(0.43, 0.75, 1, 1)

        def label(text, frame, font, ink):
            field = a.NSTextField.labelWithString_(text)
            field.setFrame_(frame)
            field.setFont_(font)
            field.setTextColor_(ink)
            field.setLineBreakMode_(a.NSLineBreakByTruncatingTail)
            view.addSubview_(field)
            return field

        self.digit = label(
            "",
            ((12, 19), (56, 56)),
            a.NSFont.monospacedDigitSystemFontOfSize_weight_(44, 0.4),
            blue,
        )
        self.digit.setAlignment_(a.NSTextAlignmentCenter)
        label(
            "即将开始录制",
            ((78, 49), (178, 24)),
            a.NSFont.boldSystemFontOfSize_(17),
            a.NSColor.whiteColor(),
        )
        self.hint = label(
            "",
            ((78, 27), (178, 19)),
            a.NSFont.systemFontOfSize_(13),
            color(0.84, 0.86, 0.91, 1),
        )
        self.bar = a.NSView.alloc().initWithFrame_(((20, 12), (232, 3)))
        self.bar.setWantsLayer_(True)
        self.bar.layer().setCornerRadius_(1.5)
        self.bar.layer().setBackgroundColor_(blue.CGColor())
        view.addSubview_(self.bar)

    def sync(self, job):
        if self.job and self.job is not job:
            self.dismiss()
        if not job:
            return
        if not self.job:
            if not job.state.get("countdown"):
                return
            job.countdown_hidden.clear()
            self.job = job
        # Recheck after claiming the overlay in case the worker has reached zero.
        remaining = job.state.get("countdown")
        if not remaining:
            self.dismiss()
            return
        if remaining == self.remaining:
            return
        self.remaining = remaining
        self.digit.setStringValue_(str(remaining))
        self.bar.setFrameSize_((232 * remaining / job.countdown_seconds, 3))
        if not self.panel.isVisible():
            target = job.target
            self.hint.setStringValue_(
                f"录制范围 · {target.app}"
                if target and target.id < 0
                else "请切换到" + (target.app if target else "目标窗口")
            )
            mouse = a.NSEvent.mouseLocation()
            screen = next(
                (s for s in a.NSScreen.screens() if a.NSMouseInRect(mouse, s.frame(), False)),
                a.NSScreen.mainScreen(),
            )
            frame = screen.visibleFrame()
            self.panel.setFrameTopLeftPoint_((a.NSMidX(frame) - 136, a.NSMaxY(frame) - 64))
            self.panel.orderFrontRegardless()

    def dismiss(self):
        self.panel.orderOut_(None)
        self.job.countdown_hidden.set()
        self.job = self.remaining = None


# Use informal delegate conformance so PyObjC keeps WebKit's completion-block metadata.
class ProjectWindow(a.NSObject):
    @objc.python_method
    def setup(self, runtime):
        self.runtime = runtime
        self.base = runtime.server.url
        self.allowed = re.compile(
            re.escape(self.base) + rf"(?:p/{PROJECT_ID}/|#(?:record|permissions))?"
        )
        style = (
            a.NSWindowStyleMaskTitled
            | a.NSWindowStyleMaskClosable
            | a.NSWindowStyleMaskMiniaturizable
            | a.NSWindowStyleMaskResizable
        )
        screen = a.NSScreen.mainScreen().visibleFrame().size
        size = (min(1440, round(screen.width * 0.93)), min(960, round(screen.height * 0.93)))
        self.window = a.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            ((0, 0), size), style, a.NSBackingStoreBuffered, False
        )
        self.window.setReleasedWhenClosed_(False)
        self.set_appearance(runtime.server.appearance)
        self.window.setTitle_("ClickDoc")
        self.window.setContentMinSize_((min(size[0], 920), min(size[1], 600)))
        self.window.setCollectionBehavior_(a.NSWindowCollectionBehaviorFullScreenPrimary)
        self.window.center()
        self.window.setFrameAutosaveName_("clickdoc.project")
        self.window.setDelegate_(self)
        config = wk.WKWebViewConfiguration.alloc().init()
        config.setWebsiteDataStore_(wk.WKWebsiteDataStore.nonPersistentDataStore())
        config.preferences().setJavaScriptCanOpenWindowsAutomatically_(False)
        self.view = wk.WKWebView.alloc().initWithFrame_configuration_(((0, 0), size), config)
        self.view.setNavigationDelegate_(self)
        self.view.setUIDelegate_(self)
        # Switching tabs or opening a sheet does not navigate WKWebView.
        self.view.addObserver_forKeyPath_options_context_(self, "title", 0, None)
        self.view.setAutoresizingMask_(a.NSViewWidthSizable | a.NSViewHeightSizable)
        self.window.setContentView_(self.view)

    def observeValueForKeyPath_ofObject_change_context_(self, key, view, change, context):
        if key == "title" and view == self.view:
            title = view.title() or ""
            if title.startswith("ClickDoc — "):
                self.window.setTitle_(title)
            return
        objc.super(ProjectWindow, self).observeValueForKeyPath_ofObject_change_context_(
            key, view, change, context
        )

    @objc.python_method
    def set_appearance(self, mode):
        names = {"light": a.NSAppearanceNameAqua, "dark": a.NSAppearanceNameDarkAqua}
        self.window.setAppearance_(
            a.NSAppearance.appearanceNamed_(names[mode]) if mode in names else None
        )

    @objc.python_method
    def restore(self):
        if self.window.isMiniaturized():
            self.window.deminiaturize_(None)
        a.NSApp.unhide_(None)
        a.NSApp.activateIgnoringOtherApps_(True)
        self.window.makeKeyAndOrderFront_(None)

    @objc.python_method
    def navigate(self, suffix):
        url = self.base + suffix
        if not self.allowed.fullmatch(url):
            raise ValueError("无效的本地项目地址")
        self.restore()
        self.view.loadRequest_(a.NSURLRequest.requestWithURL_(a.NSURL.URLWithString_(url)))

    @objc.python_method
    def is_editing(self):
        url = self.view.URL()
        return bool(url and url.absoluteString().startswith(self.base + "p/"))

    @objc.python_method
    def after_save(self, proceed, *, on_failure=None):
        # Menu and Dock actions bypass the editor's own navigation handlers.
        if not self.is_editing():
            proceed()
            return

        def finished(result, error):
            if error or not result:
                if on_failure:
                    on_failure()
                self.restore()
                self.runtime.events.put(("warning", "草稿尚未保存，请检查保存状态后再试。"))
            else:
                proceed()

        self.view.callAsyncJavaScript_arguments_inFrame_inContentWorld_completionHandler_(
            """if (typeof saveDraft !== 'function' || !projectId) return true;
               return savedRevision === draftRevision || await saveDraft();""",
            {},
            None,
            wk.WKContentWorld.pageWorld(),
            finished,
        )

    def windowShouldClose_(self, sender):
        # Keep this page, its undo history and any open dialogs in memory.
        a.NSApp.hide_(None)
        return False

    def webView_decidePolicyForNavigationAction_decisionHandler_(self, view, action, decide):
        url = action.request().URL()
        frame = action.targetFrame()
        ok = (
            frame
            and frame.isMainFrame()
            and url
            and self.allowed.fullmatch(url.absoluteString())
        )
        decide(wk.WKNavigationActionPolicyAllow if ok else wk.WKNavigationActionPolicyCancel)

    def webView_didFinishNavigation_(self, view, navigation):
        url = view.URL().absoluteString()
        match = re.fullmatch(re.escape(self.base) + rf"p/({PROJECT_ID})/", url)
        if match or not self.runtime.interrupted:
            try:
                self.runtime.editing(match[1] if match else None)
            except OSError as exc:
                self.runtime.events.put(
                    ("warning", f"无法记录编辑位置，草稿仍会自动保存。{exc}")
                )

    def webViewWebContentProcessDidTerminate_(self, view):
        view.reload()

    def webView_runOpenPanelWithParameters_initiatedByFrame_completionHandler_(
        self, view, params, frame, complete
    ):
        panel = a.NSOpenPanel.openPanel()
        panel.setCanChooseFiles_(True)
        panel.setCanChooseDirectories_(False)
        panel.setAllowsMultipleSelection_(params.allowsMultipleSelection())
        panel.beginSheetModalForWindow_completionHandler_(
            self.window,
            lambda answer: complete(panel.URLs() if answer == a.NSModalResponseOK else None),
        )

    @objc.python_method
    def save_backup(self, pid, revision):
        self.restore()
        panel = a.NSSavePanel.savePanel()
        panel.setNameFieldStringValue_(f"clickdoc-{pid}.clickdoc")
        panel.setCanCreateDirectories_(True)
        panel.setAllowedFileTypes_(["clickdoc"])

        def selected(answer):
            if answer == a.NSModalResponseOK:
                self.runtime.write_backup(pid, revision, str(panel.URL().path()))

        panel.beginSheetModalForWindow_completionHandler_(self.window, selected)
