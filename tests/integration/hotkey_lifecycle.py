"""在专用 Tk 测试窗中验证真实键盘钩子、按住、改绑及已占用组合回滚。"""
import ctypes as c
import time
import tkinter as tk
from voiceflow import injector as inj
from voiceflow.hotkey import Hotkey

root = tk.Tk()
root.title("VoiceFlow 热键测试")
root.update()
root.focus_force()
root.update()
seen = []
h = Hotkey(lambda: seen.append(1))


def press(vk):
    hwnd, _ = inj.focus()
    pid = c.c_ulong()
    inj.thread_id(hwnd,c.byref(pid))
    import os
    assert pid.value == os.getpid(), "热键测试窗未获焦点"
    scan = lambda key: inj.u.MapVirtualKeyW(key,0)
    inj.send([(0,scan(key),8) for key in (17,16,vk,vk,vk)])
    time.sleep(.12)
    inj.send([(0,scan(key),10) for key in (vk,16,17)])
    time.sleep(.12)


try:
    h.bind("ctrl+shift+f9")
    press(0x78)
    assert len(seen)==1, f"按住产生 {len(seen)} 次触发"
    h.bind("ctrl+shift+f10")
    press(0x78)
    assert len(seen)==1
    press(0x79)
    assert len(seen)==2
    assert inj.u.RegisterHotKey(None, 198, 6, 0x7a)
    try:
        try:
            h.bind("ctrl+shift+f11")
        except ValueError:
            pass
        else:
            raise AssertionError("未检测系统注册的冲突组合")
        assert h.combo == "ctrl+shift+f10"
    finally:
        inj.u.UnregisterHotKey(None,198)
    print("PASS real keyboard hook, no typematic toggles, live rebinding, conflict rollback")
finally:
    h.close()
    root.destroy()
