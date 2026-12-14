"""用独立窗口站测试 Win32 剪贴板，绝不改动交互桌面上的剪贴板。"""
import ctypes as c
from ctypes import wintypes as w
from unittest.mock import patch
from voiceflow.config import Config
from voiceflow import injector as inj


def run():
    create_station = inj.api(inj.u, "CreateWindowStationW", inj.P, w.LPCWSTR, w.DWORD, w.DWORD, inj.P)
    set_station = inj.api(inj.u, "SetProcessWindowStation", w.BOOL, inj.P)
    create_desktop = inj.api(inj.u, "CreateDesktopW", inj.P, w.LPCWSTR, inj.P, inj.P, w.DWORD, w.DWORD, inj.P)
    set_desktop = inj.api(inj.u, "SetThreadDesktop", w.BOOL, inj.P)
    station = create_station(None, 0, 0xF037F, None)
    if not station or not set_station(station):
        raise c.WinError(c.get_last_error())
    desk = create_desktop("VoiceFlowTest", None, None, 0, 0xF01FF, None)
    if not desk or not set_desktop(desk):
        raise c.WinError(c.get_last_error())
    with inj.clipboard():
        inj.write_text("原文")
    sent = []
    def pasted(events):
        with inj.clipboard():
            sent.append(inj.snapshot())
    with patch.object(inj, "focus", return_value=(1,2)), patch.object(inj, "send", pasted):
        inj.inject("测试短句", Config())
        assert sent == [(True,"测试短句")]
    with inj.clipboard():
        assert inj.snapshot() == (True,"原文")
        import struct
        # 1x1 的 24 位 CF_DIB，含 DWORD 对齐的蓝色像素。
        dib = struct.pack("<IiiHHIIiiII",40,1,1,1,24,0,4,0,0,0,0) + bytes([255,0,0,0])
        h = inj.alloc(2,len(dib))
        ptr = inj.lock(h)
        c.memmove(ptr,dib,len(dib))
        inj.unlock(h)
        assert inj.empty_cb() and inj.set_data(8,h)
    sequence = inj.seq_cb()
    keys = []
    with patch.object(inj, "focus", return_value=(1,2)), patch.object(inj,"send", keys.extend):
        inj.inject("甲😀",Config())
    assert len(keys) == 6 and inj.seq_cb() == sequence
    with inj.clipboard():
        h = inj.get_data(8)
        ptr = inj.lock(h)
        assert c.string_at(ptr,len(dib)) == dib
        inj.unlock(h)
    print("PASS native text restore; native DIB preserved; surrogate-pair events (SendInput mocked)")


if __name__ == "__main__":
    run()
