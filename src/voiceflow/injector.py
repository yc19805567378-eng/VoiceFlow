import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
import time

u = c.WinDLL("user32", use_last_error=True)
k = c.WinDLL("kernel32", use_last_error=True)
P = c.c_void_p
U = w.UINT
D = w.DWORD
I = c.c_int


def api(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


foreground = api(u, "GetForegroundWindow", P)
thread_id = api(u, "GetWindowThreadProcessId", D, P, P)
gui_info = api(u, "GetGUIThreadInfo", w.BOOL, D, P)
key_state = api(u, "GetAsyncKeyState", c.c_short, I)
send_input = api(u, "SendInput", U, U, P, I)
message = api(u, "SendMessageTimeoutW", c.c_ssize_t, P, U, c.c_size_t, c.c_ssize_t, U, U, P)
create = api(u, "CreateWindowExW", P, D, w.LPCWSTR, w.LPCWSTR, D, I,I,I,I, P,P,P,P)
destroy = api(u, "DestroyWindow", w.BOOL, P)
open_cb = api(u, "OpenClipboard", w.BOOL, P)
close_cb = api(u, "CloseClipboard", w.BOOL)
empty_cb = api(u, "EmptyClipboard", w.BOOL)
enum_fmt = api(u, "EnumClipboardFormats", U, U)
seq_cb = api(u, "GetClipboardSequenceNumber", D)
get_data = api(u, "GetClipboardData", P, U)
set_data = api(u, "SetClipboardData", P, U, P)
alloc = api(k, "GlobalAlloc", P, U, c.c_size_t)
lock = api(k, "GlobalLock", P, P)
unlock = api(k, "GlobalUnlock", w.BOOL, P)
free = api(k, "GlobalFree", P, P)


class GuiInfo(c.Structure):
    _fields_ = [("size", D), ("flags", D), ("active", P), ("focus", P), ("capture", P),
                ("menu", P), ("move", P), ("caret", P), ("rect", w.RECT)]


def focus():
    hwnd = foreground()
    if not hwnd:
        return None, None
    info = GuiInfo()
    info.size = c.sizeof(info)
    if not gui_info(thread_id(hwnd, None), c.byref(info)):
        return hwnd, None
    return hwnd, info.focus


class Key(c.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", D), ("time", D), ("extra", c.c_size_t)]


class Payload(c.Union):
    _fields_ = [("key", Key), ("mouse_padding", c.c_byte * (32 if c.sizeof(P) == 8 else 24))]


class Input(c.Structure):
    _fields_ = [("kind", D), ("payload", Payload)]


def send(keys):
    events = (Input * len(keys))(*(Input(1, Payload(key=Key(vk, unit, flags, 0, 0)))
                                  for vk, unit, flags in keys))
    if send_input(len(events), events, c.sizeof(Input)) != len(events):
        raise RuntimeError("系统未接收全部输入事件，请检查窗口权限并核对已输入部分")


@contextmanager
def clipboard():
    # EmptyClipboard 需要有效所有者。创建消息窗口，不改变前台焦点。
    hwnd = create(0, "STATIC", "VoiceFlowClipboard", 0, 0,0,0,0, -3,None,None,None)
    if not hwnd:
        raise c.WinError(c.get_last_error())
    try:
        for _ in range(12):
            if open_cb(hwnd):
                break
            time.sleep(.025)
        else:
            raise RuntimeError("剪贴板被占用，请关闭占用程序后重试")
        try:
            yield
        finally:
            close_cb()
    finally:
        destroy(hwnd)


def snapshot():
    fmt = 0
    formats = set()
    while True:
        c.set_last_error(0)
        fmt = enum_fmt(fmt)
        if not fmt:
            if c.get_last_error():
                raise c.WinError(c.get_last_error())
            break
        formats.add(fmt)
    if formats - {1, 7, 13, 16}:
        return False, None
    if not formats:
        return True, None
    ptr = get_data(13)
    addr = lock(ptr) if ptr else None
    if not addr:
        return False, None
    try:
        return True, c.wstring_at(addr)
    finally:
        unlock(ptr)


def write_text(text):
    if text is None:
        if not empty_cb():
            raise c.WinError(c.get_last_error())
        return
    data = text.encode("utf-16-le") + b"\0\0"
    handle = alloc(2, len(data))
    if not handle:
        raise MemoryError("剪贴板内存不足")
    try:
        addr = lock(handle)
        if not addr:
            raise c.WinError(c.get_last_error())
        c.memmove(addr, data, len(data))
        unlock(handle)
        if not empty_cb() or not set_data(13, handle):
            raise c.WinError(c.get_last_error())
        handle = None
    finally:
        if handle:
            free(handle)


def inject(text, cfg):
    target = focus()
    deadline = time.monotonic() + 3
    while any(key_state(key) & 0x8000 for key in (16,17,18)):
        if time.monotonic() >= deadline:
            raise RuntimeError("修饰键仍按下，请松开后手动粘贴")
        time.sleep(.02)

    def check():
        if not target[0] or focus() != target:
            raise RuntimeError("焦点已变化，请手动粘贴到目标窗口")
    check()
    if cfg.output_mode == "paste":
        with clipboard():
            safe, old = snapshot()
            if safe:
                write_text(text)
        if safe:
            sequence = seq_cb()
            # 再确认一次内容，避免把用户新复制的文字当成本次输出。
            with clipboard():
                if seq_cb() != sequence or snapshot() != (True, text):
                    raise RuntimeError("剪贴板内容已变化，请手动复制待上屏文本")
            check()
            send([(17,0,0),(86,0,0),(86,0,2),(17,0,2)])
            if cfg.restore_clipboard:
                time.sleep(.28)
                with clipboard():
                    if seq_cb() == sequence:
                        write_text(old)
            return
    units = text.encode("utf-16-le")
    for i in range(0, len(units), 2):
        check()
        unit = int.from_bytes(units[i:i+2], "little")
        if cfg.output_mode == "wm_char":
            if not target[1] or not message(target[1], 0x102, unit, 1, 2, 200, None):
                raise RuntimeError("目标控件未响应 WM_CHAR，请核对已输入部分")
        else:
            send([(0,unit,4),(0,unit,6)])
