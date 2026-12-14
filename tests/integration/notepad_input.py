"""在专用的临时记事本文档中验证实际 SendInput。"""
import ctypes as c
from ctypes import wintypes as w
import subprocess
import time
from dataclasses import replace
from voiceflow.config import Config
from voiceflow import injector as inj


def main():
    proc = subprocess.Popen(["notepad.exe"])
    find_child = inj.api(inj.u, "FindWindowExW", inj.P, inj.P, inj.P, w.LPCWSTR,w.LPCWSTR)
    get_text = inj.api(inj.u,"SendMessageW", c.c_ssize_t, inj.P, w.UINT, c.c_size_t, inj.P)
    enum = inj.api(inj.u,"EnumWindows", w.BOOL, inj.P, inj.P)
    activate = inj.api(inj.u,"SetForegroundWindow",w.BOOL,inj.P)
    windows = []
    @c.WINFUNCTYPE(w.BOOL,inj.P,inj.P)
    def collect(hwnd,lparam):
        pid = w.DWORD()
        inj.thread_id(hwnd,c.byref(pid))
        if pid.value == proc.pid and find_child(hwnd,None,"Edit",None):
            windows.append(hwnd)
        return True
    try:
        for _ in range(60):
            enum(collect,None)
            if windows:
                break
            time.sleep(.05)
        assert windows, "没有找到本次启动的记事本"
        hwnd = windows[0]
        edit = find_child(hwnd,None,"Edit",None)
        inj.api(inj.u,"ShowWindow",w.BOOL,inj.P,c.c_int)(hwnd,9)
        # 测试装置将专用空白文档置前；产品 injector 不激活窗口。
        attach = inj.api(inj.u,"AttachThreadInput",w.BOOL,w.DWORD,w.DWORD,w.BOOL)
        current = inj.k.GetCurrentThreadId()
        front = inj.thread_id(inj.foreground(),None)
        joined = current != front and attach(current,front,True)
        try:
            activate(hwnd)
            target_thread = inj.thread_id(hwnd,None)
            joined_target = target_thread != current and attach(current,target_thread,True)
            try:
                inj.api(inj.u,"SetFocus",inj.P,inj.P)(edit)
            finally:
                if joined_target:
                    attach(current,target_thread,False)
        finally:
            if joined:
                attach(current,front,False)
        time.sleep(.25)
        sample = ""
        for mode, text in (("unicode","你好，"),("paste","今天天气不错"),("wm_char","。")):
            assert inj.focus() == (hwnd,edit), f"测试窗口没有焦点，实际 {inj.focus()}，预期 {(hwnd, edit)}"
            inj.inject(text,replace(Config(),output_mode=mode))
            time.sleep(.15)
            sample += text
            buf = c.create_unicode_buffer(100)
            get_text(edit,13,100,buf)
            assert buf.value == sample, mode
            print("PASS Notepad",mode)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait()


if __name__ == "__main__":
    main()
