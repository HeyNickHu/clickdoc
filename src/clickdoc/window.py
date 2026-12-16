"""Platform backends return global coordinates in the same units as mouse events."""

import os
import sys
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Window:
    id: int
    pid: int
    app: str
    title: str
    left: int
    top: int
    width: int
    height: int

    @property
    def bounds(self) -> dict[str, int]:
        return {"left": self.left, "top": self.top, "width": self.width, "height": self.height}

    def contains(self, x: float, y: float) -> bool:
        return (
            self.left <= x < self.left + self.width and self.top <= y < self.top + self.height
        )

    def matches(self, other: "Window | None") -> bool:
        # A tab change or document edit can change the title without changing the window.
        return other is not None and (self.id, self.pid) == (other.id, other.pid)


def prepare_desktop() -> None:
    """Called before importing pynput or opening any screen handles."""
    if sys.platform == "darwin":
        import Quartz
        from ApplicationServices import AXIsProcessTrusted

        missing = []
        if not AXIsProcessTrusted():
            missing.append("辅助功能")
        if (
            hasattr(Quartz, "CGPreflightScreenCaptureAccess")
            and not Quartz.CGPreflightScreenCaptureAccess()
        ):
            missing.append("屏幕录制（屏幕与系统音频录制）")
        if missing:
            raise RuntimeError(
                "请在「系统设置 → 隐私与安全性」中为"
                + ("clickdoc" if getattr(sys, "frozen", False) else "终端或 IDE")
                + "开启"
                + "、".join(missing)
                + "。更改后请完全退出并重新打开应用。"
            )
    elif sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except AttributeError:
            ctypes.windll.user32.SetProcessDPIAware()
    elif sys.platform == "linux":
        if not os.environ.get("DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland":
            raise RuntimeError("需要 X11 桌面和 DISPLAY，请登录 Xorg 会话后重试。")
    else:
        raise RuntimeError("仅支持 macOS、Windows 和 Linux X11。")


def _mac_window(rows, pid: int, point) -> Window | None:
    for row in rows:
        app = row.get("kCGWindowOwnerName", "")
        if row.get("kCGWindowAlpha", 1) <= 0 or not row.get("kCGWindowIsOnscreen", True):
            continue
        b = row["kCGWindowBounds"]
        window = Window(
            int(row["kCGWindowNumber"]),
            int(row["kCGWindowOwnerPID"]),
            app,
            row.get("kCGWindowName") or "",
            *(round(b[k]) for k in ("X", "Y", "Width", "Height")),
        )
        if window.width <= 1 or window.height <= 1:
            continue
        # The Dock publishes a transparent full-display surface at level 20.
        if row["kCGWindowLayer"] == 20:
            continue
        if row["kCGWindowLayer"] != 0 or app in {
            "Window Server",
            "Dock",
            "Spotlight",
            "SystemUIServer",
            "Control Center",
        }:
            # A floating panel can cover part of an otherwise active window.
            if point and window.contains(*point) and row["kCGWindowLayer"] >= 0:
                return None
            continue
        return window if window.pid == pid else None
    return None


def _darwin(point):
    import objc
    import Quartz as q
    from AppKit import NSWorkspace

    with objc.autorelease_pool():
        active = NSWorkspace.sharedWorkspace().frontmostApplication()
        if not active:
            return None
        rows = q.CGWindowListCopyWindowInfo(
            q.kCGWindowListOptionOnScreenOnly | q.kCGWindowListExcludeDesktopElements,
            q.kCGNullWindowID,
        )
        return _mac_window(rows or [], active.processIdentifier(), point)


def _windows(point, handle=None):
    import ctypes as c
    from ctypes import wintypes as w

    api = c.windll.user32
    api.GetForegroundWindow.restype = w.HWND
    handle = handle or api.GetForegroundWindow()
    if not handle or api.IsIconic(w.HWND(handle)):
        return None
    hwnd = w.HWND(handle)
    if point:
        api.WindowFromPoint.restype = api.GetAncestor.restype = w.HWND
        hit = api.WindowFromPoint(w.POINT(*map(int, point)))
        if not hit or api.GetAncestor(w.HWND(hit), 2) != handle:  # GA_ROOT
            return None
    rect = w.RECT()
    pid = w.DWORD()
    api.GetWindowThreadProcessId(hwnd, c.byref(pid))
    name = c.create_unicode_buffer(512)
    api.GetClassNameW(hwnd, name, len(name))
    if name.value in {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}:
        return None
    title = c.create_unicode_buffer(1024)
    api.GetWindowTextW(hwnd, title, len(title))
    if not api.GetWindowRect(hwnd, c.byref(rect)):
        return None
    return Window(
        handle,
        pid.value,
        name.value,
        title.value,
        rect.left,
        rect.top,
        rect.right - rect.left,
        rect.bottom - rect.top,
    )


@lru_cache(maxsize=1)
def _display():
    from Xlib.display import Display

    return Display()


def _linux(point, handle=None):
    from Xlib import X, error

    display = _display()
    root = display.screen().root

    def prop(win, name):
        value = win.get_full_property(display.intern_atom(name), X.AnyPropertyType)
        return value.value if value is not None and len(value.value) else None

    try:
        active = [handle] if handle else prop(root, "_NET_ACTIVE_WINDOW")
        if active is None or not active[0]:
            return None
        win = display.create_resource_object("window", active[0])
        if win.get_attributes().map_state != X.IsViewable:
            return None
        if point:
            # Account for window-manager frames around the active client.
            frame = win
            while (parent := frame.query_tree().parent) != root:
                frame = parent
            if root.translate_coords(root, *map(int, point)).child != frame:
                return None
        pos = root.translate_coords(win, 0, 0)
        geo = win.get_geometry()
        pid = prop(win, "_NET_WM_PID")
        title = prop(win, "_NET_WM_NAME")
        return Window(
            win.id,
            int(pid[0]) if pid is not None else 0,
            (win.get_wm_class() or ("X11",))[-1],
            title.decode("utf-8", "replace") if title else win.get_wm_name() or "",
            pos.x,
            pos.y,
            geo.width,
            geo.height,
        )
    except error.BadWindow:
        return None


def active_window(point: tuple[float, float] | None = None) -> Window | None:
    if sys.platform == "darwin":
        import objc

        with objc.autorelease_pool():
            return _darwin(point)
    if sys.platform == "win32":
        return _windows(point)
    if sys.platform == "linux":
        return _linux(point)
    raise RuntimeError("不支持的桌面平台")


def visible_windows():
    """Enumerate user windows without changing focus or raising them."""
    if sys.platform == "darwin":
        import objc
        import Quartz as q

        with objc.autorelease_pool():
            rows = q.CGWindowListCopyWindowInfo(
                q.kCGWindowListOptionOnScreenOnly | q.kCGWindowListExcludeDesktopElements, 0
            )
            for row in rows or ():
                window = _mac_window([row], int(row["kCGWindowOwnerPID"]), None)
                if (
                    window
                    and window.pid != os.getpid()
                    and window.width >= 64
                    and window.height >= 48
                ):
                    yield window
    elif sys.platform == "win32":
        import ctypes as c
        from ctypes import wintypes as w

        api = c.windll.user32
        windows = []

        @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def visit(handle, _):
            if api.IsWindowVisible(w.HWND(handle)):
                win = _windows(None, handle)
                if win and win.title and win.width >= 64 and win.height >= 48:
                    windows.append(win)
            return True

        api.EnumWindows(visit, 0)
        yield from windows
    else:
        from Xlib import X

        display = _display()
        root = display.screen().root
        listing = root.get_full_property(
            display.intern_atom("_NET_CLIENT_LIST_STACKING"), X.AnyPropertyType
        )
        if listing is not None:
            for handle in reversed(listing.value):
                win = _linux(None, int(handle))
                if win and win.width >= 64 and win.height >= 48:
                    yield win


def button_title(x, y, pid):
    """Read only short action labels, never field values, selected text or keyboard input."""
    if sys.platform != "darwin":
        return ""
    import ApplicationServices as ax
    import objc

    def attribute(element, name):
        err, value = ax.AXUIElementCopyAttributeValue(element, name, None)
        return None if err else value

    with objc.autorelease_pool():
        system = ax.AXUIElementCreateSystemWide()
        ax.AXUIElementSetMessagingTimeout(system, 0.08)
        err, element = ax.AXUIElementCopyElementAtPosition(system, x, y, None)
        if err or not element:
            return ""
        if pid and ax.AXUIElementGetPid(element, None) != (0, pid):
            return ""
        for _ in range(5):
            ax.AXUIElementSetMessagingTimeout(element, 0.08)
            role = attribute(element, "AXRole")
            if role in (
                "AXButton",
                "AXMenuItem",
                "AXMenuBarItem",
                "AXCheckBox",
                "AXRadioButton",
                "AXPopUpButton",
                "AXMenuButton",
                "AXDisclosureTriangle",
                "AXLink",
                "AXTab",
                "AXSwitch",
            ):
                for name in ("AXTitle", "AXDescription", "AXHelp"):
                    label = attribute(element, name)
                    if not isinstance(label, str):
                        continue
                    label = label.strip()
                    if (
                        0 < len(label) <= 48
                        and label.isprintable()
                        and "://" not in label
                        and not label.lower().startswith(("mailto:", "tel:"))
                    ):
                        return f"点击「{label}」"
                break
            if role not in ("AXStaticText", "AXImage", "AXGroup"):
                break
            element = attribute(element, "AXParent")
            if not element:
                break
    return ""
