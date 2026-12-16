"""Register discrete macOS hotkeys without listening to the keyboard stream."""

import ctypes as c

from .preferences import DEFAULTS, KEY_LABELS

# Carbon virtual key codes and event constants from the macOS HIToolbox SDK.
KEYS = {"record": 1, "pause": 2, "undo": 3}
CODES = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        (
            0,
            11,
            8,
            2,
            14,
            3,
            5,
            4,
            34,
            38,
            40,
            37,
            46,
            45,
            31,
            35,
            12,
            15,
            1,
            17,
            32,
            9,
            13,
            7,
            16,
            6,
        ),
    )
)
MASKS = {"⌘": 1 << 8, "⇧": 1 << 9, "⌥": 1 << 11, "⌃": 1 << 12}
SIGNATURE = int.from_bytes(b"cDoc", "big")
CALLBACK = c.CFUNCTYPE(c.c_int32, c.c_void_p, c.c_void_p, c.c_void_p)


class Pair(c.Structure):
    _fields_ = [("first", c.c_uint32), ("second", c.c_uint32)]


def _api():
    api = c.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    ptr = c.c_void_p
    uint = c.c_uint32
    api.GetApplicationEventTarget.argtypes = []
    api.GetApplicationEventTarget.restype = ptr
    api.GetEventKind.argtypes = [ptr]
    api.GetEventKind.restype = uint
    api.GetEventParameter.argtypes = [ptr, uint, uint, ptr, uint, ptr, ptr]
    api.InstallEventHandler.argtypes = [
        ptr,
        CALLBACK,
        uint,
        c.POINTER(Pair),
        ptr,
        c.POINTER(ptr),
    ]
    api.RegisterEventHotKey.argtypes = [uint, uint, Pair, ptr, uint, c.POINTER(ptr)]
    api.UnregisterEventHotKey.argtypes = [ptr]
    api.RemoveEventHandler.argtypes = [ptr]
    return api


class Shortcuts:
    def __init__(self, send):
        self.api = api = _api()
        self.target = api.GetApplicationEventTarget()
        self.handler = c.c_void_p()
        self.registrations = {}
        self.held = set()
        self.keys = DEFAULTS["keys"]
        self.send = send
        self.callback = CALLBACK(self._handle)
        keyboard = int.from_bytes(b"keyb", "big")
        events = (Pair * 2)(Pair(keyboard, 5), Pair(keyboard, 6))
        if api.InstallEventHandler(
            self.target, self.callback, 2, events, None, c.byref(self.handler)
        ):
            raise RuntimeError("无法启用系统快捷键")

    def _handle(self, _, event, context):
        ident = Pair()
        status = self.api.GetEventParameter(
            event,
            int.from_bytes(b"----", "big"),
            int.from_bytes(b"hkid", "big"),
            None,
            c.sizeof(ident),
            None,
            c.byref(ident),
        )
        if status or ident.first != SIGNATURE or ident.second not in KEYS.values():
            return -9874  # eventNotHandledErr
        key = ident.second
        if self.api.GetEventKind(event) == 6:
            self.held.discard(key)
        elif key not in self.held:
            self.held.add(key)
            self.send(next(name for name, code in KEYS.items() if code == key))
        return 0

    def sync(self, enabled, recording):
        required = set(KEYS) if recording else {"record"}
        if not enabled:
            required.clear()
        for name in self.registrations.keys() - required:
            self.api.UnregisterEventHotKey(self.registrations.pop(name))
            self.held.discard(KEYS[name])
        for name in required - self.registrations.keys():
            ref = c.c_void_p()
            value = self.keys[name]
            code = CODES[value[-1]]
            modifiers = sum(MASKS[c] for c in value[:-1])
            if not self.api.RegisterEventHotKey(
                code, modifiers, Pair(SIGNATURE, KEYS[name]), self.target, 0, c.byref(ref)
            ):
                self.registrations[name] = ref
        return required - self.registrations.keys()

    def configure(self, keys, enabled):
        # Temporarily register all three, including recording-only commands.
        previous = self.keys
        self.sync(False, False)
        self.keys = keys
        missing = self.sync(enabled, True)
        if missing:
            self.sync(False, False)
            self.keys = previous
            name = min(missing)
            raise ValueError(f"「{KEY_LABELS[name]}」的 {keys[name]} 已被占用或不可用，请更换")
        self.sync(enabled, False)

    def close(self):
        self.sync(False, False)
        if self.handler.value:
            self.api.RemoveEventHandler(self.handler)
            self.handler = c.c_void_p()
