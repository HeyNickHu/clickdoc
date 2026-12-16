"""Floating recording controls. AppKit has its own process and main event loop."""

import subprocess
import sys
from contextlib import contextmanager
from functools import lru_cache


def _highlight(buttons, hovered):
    from AppKit import NSColor

    for button in buttons:
        alpha = 0.20 if button == hovered and button.isEnabled() else 0
        if button.tag() == 2:
            color = NSColor.colorWithSRGBRed_green_blue_alpha_(0.97, 0.29, 0.28, 0.72 + alpha)
        else:
            color = NSColor.colorWithWhite_alpha_(1, alpha)
        button.layer().setBackgroundColor_(color.CGColor())


@lru_cache(maxsize=1)
def _target_class():
    from AppKit import NSButton, NSCursor, NSObject, NSPointInRect

    class ClickdocControlTarget(NSObject):
        def press_(self, button):
            self.dispatch(("pause", "undo", "stop")[button.tag()])

        def cursorUpdate_(self, event):
            view = event.window().contentView()
            point = view.convertPoint_fromView_(event.locationInWindow(), None)
            if not NSPointInRect(point, view.bounds()):
                return
            for control in view.subviews():
                if isinstance(control, NSButton) and NSPointInRect(point, control.frame()):
                    cursor = (
                        NSCursor.pointingHandCursor()
                        if control.isEnabled()
                        else NSCursor.arrowCursor()
                    )
                    _highlight(self.buttons, control)
                    cursor.set()
                    return
            _highlight(self.buttons, None)
            NSCursor.openHandCursor().set()

        def mouseMoved_(self, event):
            self.cursorUpdate_(event)

        def mouseEntered_(self, event):
            self.cursorUpdate_(event)

        def mouseExited_(self, event):
            _highlight(self.buttons, None)
            NSCursor.arrowCursor().set()

    return ClickdocControlTarget


class MacBar:
    hide_for_shot = False

    def __init__(self, send):
        import AppKit as a
        import Quartz  # noqa: F401 - register CGColor with PyObjC

        self.app = a.NSApplication.sharedApplication()
        # Register AppKit controls without activating the helper over the target.
        self.app.setActivationPolicy_(a.NSApplicationActivationPolicyProhibited)
        self.app.finishLaunching()
        self.app.setActivationPolicy_(a.NSApplicationActivationPolicyAccessory)
        screen = a.NSScreen.mainScreen().visibleFrame()
        w, h = 344, 46
        origin = (screen.origin.x + (screen.size.width - w) / 2, screen.origin.y + 24)
        panel = a.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            (origin, (w, h)),
            a.NSWindowStyleMaskNonactivatingPanel,
            a.NSBackingStoreBuffered,
            False,
        )
        panel.setReleasedWhenClosed_(False)
        panel.setLevel_(a.NSStatusWindowLevel + 1)
        panel.setHidesOnDeactivate_(False)
        panel.setCollectionBehavior_(
            a.NSWindowCollectionBehaviorCanJoinAllSpaces
            | a.NSWindowCollectionBehaviorFullScreenAuxiliary
        )
        panel.setMovableByWindowBackground_(True)
        panel.setOpaque_(False)
        panel.setBackgroundColor_(a.NSColor.clearColor())
        panel.setSharingType_(a.NSWindowSharingNone)
        view = panel.contentView()
        view.setWantsLayer_(True)
        view.layer().setCornerRadius_(14)
        view.layer().setBackgroundColor_(
            a.NSColor.colorWithSRGBRed_green_blue_alpha_(0.105, 0.109, 0.13, 0.98).CGColor()
        )
        self.label = a.NSTextField.labelWithString_("")
        self.label.setFrame_(((14, 13), (153, 20)))
        self.label.setTextColor_(a.NSColor.whiteColor())
        self.label.setFont_(a.NSFont.monospacedDigitSystemFontOfSize_weight_(13, 0.3))
        view.addSubview_(self.label)
        self.handler = _target_class().alloc().init()
        self.handler.dispatch = send
        # A nonactivating panel isn't the key window. Track its cursor even
        # when the application underneath owns a resize cursor.
        panel.setAcceptsMouseMovedEvents_(True)
        view.addTrackingArea_(
            a.NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
                view.bounds(),
                a.NSTrackingActiveAlways
                | a.NSTrackingCursorUpdate
                | a.NSTrackingMouseEnteredAndExited
                | a.NSTrackingMouseMoved
                | a.NSTrackingInVisibleRect,
                self.handler,
                None,
            )
        )
        self.buttons = []
        for i, title in enumerate(("暂停", "撤销", "结束")):
            button = a.NSButton.buttonWithTitle_target_action_(title, self.handler, "press:")
            button.setTag_(i)
            button.setFrame_(((161 + 58 * i, 8), (54, 30)))
            button.setWantsLayer_(True)
            button.layer().setCornerRadius_(8)
            button.setToolTip_(("暂停或继续录制", "撤销最近一步", "结束并保存已录制的步骤")[i])
            button.setBordered_(False)
            button.setContentTintColor_(a.NSColor.whiteColor())
            color = a.NSColor.whiteColor()
            button.setAttributedTitle_(
                a.NSAttributedString.alloc().initWithString_attributes_(
                    title, {a.NSForegroundColorAttributeName: color}
                )
            )
            view.addSubview_(button)
            self.buttons.append(button)
        self.handler.buttons = self.buttons
        _highlight(self.buttons, None)
        self.panel = panel
        panel.orderFrontRegardless()
        self.paused = None
        self.state = None
        self.update("00:00", 0, False)

    def update(self, elapsed, count, paused):
        import AppKit as a
        import objc

        with objc.autorelease_pool():
            if self.state != (elapsed, count, paused):
                self.state = elapsed, count, paused
                label = "已暂停" if paused else "●"
                self.label.setStringValue_(f"{label}  {elapsed}   {count} 步")
                self.buttons[1].setEnabled_(count > 0)
            if self.paused != paused:
                self.paused = paused
                self.label.setTextColor_(
                    a.NSColor.systemYellowColor() if paused else a.NSColor.whiteColor()
                )
                self.buttons[0].setAttributedTitle_(
                    a.NSAttributedString.alloc().initWithString_attributes_(
                        "继续" if paused else "暂停",
                        {a.NSForegroundColorAttributeName: a.NSColor.whiteColor()},
                    )
                )
            for _ in range(32):
                event = self.app.nextEventMatchingMask_untilDate_inMode_dequeue_(
                    a.NSAnyEventMask, a.NSDate.distantPast(), a.NSDefaultRunLoopMode, True
                )
                if not event:
                    break
                self.app.sendEvent_(event)
            self.app.updateWindows()
            a.NSRunLoop.currentRunLoop().runUntilDate_(
                a.NSDate.dateWithTimeIntervalSinceNow_(0.002)
            )
            frame = self.panel.frame()
            self.bounds = (
                frame.origin.x,
                a.NSScreen.screens()[0].frame().size.height
                - frame.origin.y
                - frame.size.height,
                frame.size.width,
                frame.size.height,
            )

    def close(self):
        self.panel.orderOut_(None)
        self.panel.close()


def _run_panel(channel):
    # The child owns every AppKit object. Stopping the recorder or closing its
    # pipe also stops this loop, even when the parent is busy saving a project.
    stopped = False

    def dispatch(action):
        nonlocal stopped
        if not stopped:
            stopped = action == "stop"
            channel.send(action)

    panel = MacBar(dispatch)
    try:
        state = ("00:00", 0, False)
        bounds = panel.bounds
        channel.send(bounds)
        while not stopped:
            if channel.poll(0.016):
                state = channel.recv()
            panel.update(*state)
            if not stopped and panel.bounds != bounds:
                bounds = panel.bounds
                channel.send(bounds)
    finally:
        panel.close()


class MacControls:
    hide_for_shot = False

    def __init__(self, send):
        from multiprocessing import Pipe

        self.send = send
        self.state = None
        self.stopped = False
        self.channel, child = Pipe()
        with child:
            self.process = subprocess.Popen(
                [sys.executable, "--toolbar-helper", str(child.fileno())]
                if getattr(sys, "frozen", False)
                else [sys.executable, "-I", __file__, str(child.fileno())],
                pass_fds=(child.fileno(),),
                stdin=subprocess.DEVNULL,
            )
        try:
            if not self.channel.poll(5):
                raise RuntimeError("悬浮条启动超时")
            self.bounds = self.channel.recv()
        except BaseException:
            self.close()
            raise

    def update(self, elapsed, count, paused):
        if self.stopped:
            return
        try:
            while self.channel.poll():
                event = self.channel.recv()
                if isinstance(event, tuple):
                    self.bounds = event
                else:
                    self.send(event)
                    if event == "stop":
                        self.stopped = True
                        return
            state = elapsed, count, paused
            if state != self.state:
                self.channel.send(state)
                self.state = state
        except (EOFError, OSError):
            # A closed floating window must never leave an invisible recorder.
            self.stopped = True
            self.send("stop")

    def close(self):
        self.channel.close()
        try:
            self.process.wait(timeout=0.35)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


class TkBar:
    hide_for_shot = True

    def __init__(self, send):
        import tkinter as tk

        root = self.root = tk.Tk()
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg="#1c1d22", padx=10, pady=6)
        self.label = tk.Label(root, bg="#1c1d22", fg="white", width=17, cursor="fleur")
        self.label.pack(side="left")

        def start(e):
            self.offset = e.x_root - root.winfo_x(), e.y_root - root.winfo_y()

        def drag(e):
            root.geometry(f"+{e.x_root - self.offset[0]}+{e.y_root - self.offset[1]}")

        self.label.bind("<Button-1>", start)
        self.label.bind("<B1-Motion>", drag)
        self.buttons = []
        for text, action in (("暂停", "pause"), ("撤销", "undo"), ("结束", "stop")):
            color = "#c13e43" if action == "stop" else "#373941"
            button = tk.Button(
                root,
                text=text,
                command=lambda a=action: send(a),
                cursor="hand2",
                relief="flat",
                padx=8,
                fg="white",
                bg=color,
                activeforeground="white",
                activebackground="#a72b32" if action == "stop" else "#51535b",
            )
            button.pack(side="left", padx=2)
            button.bind(
                "<Enter>", lambda e: e.widget.configure(bg=e.widget.cget("activebackground"))
            )
            button.bind("<Leave>", lambda e, normal=color: e.widget.configure(bg=normal))
            self.buttons.append(button)
        root.update_idletasks()
        root.geometry(
            f"+{max(0, (root.winfo_screenwidth() - root.winfo_width()) // 2)}+{max(0, root.winfo_screenheight() - 120)}"
        )
        self.update("00:00", 0, False)
        if sys.platform == "win32" and sys.getwindowsversion().build >= 19041:
            import ctypes as c
            from ctypes import wintypes as w

            api = c.windll.user32
            api.GetAncestor.restype = w.HWND
            hwnd = api.GetAncestor(w.HWND(root.winfo_id()), 2)
            self.hide_for_shot = not api.SetWindowDisplayAffinity(w.HWND(hwnd), 0x11)

    def update(self, elapsed, count, paused):
        self.label.configure(
            text=f"{'已暂停' if paused else '●'}  {elapsed}  {count} 步",
            fg="#ffda71" if paused else "white",
        )
        self.buttons[0].configure(text="继续" if paused else "暂停")
        self.buttons[1].configure(
            state="normal" if count else "disabled", cursor="hand2" if count else "arrow"
        )
        root = self.root
        root.update()
        self.bounds = (
            root.winfo_rootx(),
            root.winfo_rooty(),
            root.winfo_width(),
            root.winfo_height(),
        )

    def close(self):
        self.root.destroy()


@contextmanager
def screenshot(bar):
    if not bar or not bar.hide_for_shot:
        yield
        return
    # X11 and older Windows versions do not support excluding one surface.
    bar.root.withdraw()
    try:
        bar.root.update()
        bar.root.winfo_pointerxy()  # round trip through the window server
        yield
    finally:
        bar.root.deiconify()
        bar.root.update()


def create(send):
    return MacControls(send) if sys.platform == "darwin" else TkBar(send)


def run_helper(fd):
    from multiprocessing.connection import Connection

    with Connection(fd) as channel:
        try:
            _run_panel(channel)
        except (EOFError, ConnectionError, KeyboardInterrupt):
            pass


if __name__ == "__main__":
    run_helper(int(sys.argv[1]))
