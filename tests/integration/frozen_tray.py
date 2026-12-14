"""对指定发行目录实际启动 EXE，核对系统通知区、单实例、设置和退出。"""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from voiceflow import injector as inj


class IconId(c.Structure):
    _fields_ = [("size",w.DWORD),("hwnd",inj.P),("uid",w.UINT),("guid",c.c_byte*16)]


def windows(pid):
    rows = []
    @c.WINFUNCTYPE(w.BOOL,inj.P,inj.P)
    def visit(hwnd, extra):
        owner = w.DWORD()
        inj.thread_id(hwnd,c.byref(owner))
        if pid == owner.value:
            klass, title = c.create_unicode_buffer(128), c.create_unicode_buffer(128)
            inj.u.GetClassNameW(inj.P(hwnd),klass,128)
            inj.u.GetWindowTextW(inj.P(hwnd),title,128)
            rows.append((hwnd,klass.value,title.value,bool(inj.u.IsWindowVisible(inj.P(hwnd)))))
        return True
    inj.api(inj.u,"EnumWindows",w.BOOL,inj.P,inj.P)(visit,None)
    return rows


def wait_for(fn, seconds=7):
    deadline = time.monotonic()+seconds
    while time.monotonic()<deadline:
        result = fn()
        if result:
            return result
        time.sleep(.025)
    raise RuntimeError("等待超时 " + fn.__name__)


def main(exe):
    rect_fn = inj.api(c.windll.shell32,"Shell_NotifyIconGetRect",c.c_long,inj.P,inj.P)
    post = inj.api(inj.u,"PostMessageW",w.BOOL,inj.P,w.UINT,c.c_size_t,c.c_ssize_t)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env["PATH"] = os.path.join(os.environ["SYSTEMROOT"],"System32")
    start = time.monotonic()
    proc = subprocess.Popen([exe],env=env,cwd=exe.parent)
    try:
        def tray_window():
            assert proc.poll() is None,"EXE 提前退出"
            for hwnd, klass, _, _ in windows(proc.pid):
                m = re.fullmatch(r"VoiceFlow(\d+)SystemTrayIcon",klass)
                if m:
                    # pystray 0.19.5 在此版本的 Windows 后端使用默认 uID=0。
                    for uid in (0,int(m[1]) & 0xffffffff):
                        icon = IconId(c.sizeof(IconId),hwnd,uid)
                        rect = w.RECT()
                        if rect_fn(c.byref(icon),c.byref(rect)) >= 0:
                            return hwnd
        hwnd = wait_for(tray_window)
        elapsed = time.monotonic()-start
        print(f"Windows Shell tray registered in {elapsed:.3f} s",flush=True)
        assert not [r for r in windows(proc.pid) if r[3]],"发现可见主窗"
        sub = subprocess.run([exe],timeout=7,env=env)
        assert sub.returncode == 0 and proc.poll() is None
        print("PASS no main window and second instance exits",flush=True)
        post(hwnd,0x40b,0,0x202)
        def settings():
            return next((h for h,_,t,v in windows(proc.pid) if v and t=="VoiceFlow 设置"),None)
        setting = wait_for(settings)
        post(setting,0x10,0,0)
        wait_for(lambda: not settings())
        assert proc.poll() is None
        print("PASS tray opens settings; closing hides window",flush=True)
        post(hwnd,0x40b,0,0x205)
        def menu():
            return next((h for h,cl,_,v in windows(proc.pid) if cl=="#32768" and v),None)
        popup = wait_for(menu)
        hmenu = inj.api(inj.u,"SendMessageW",inj.P,inj.P,w.UINT,c.c_size_t,inj.P)(popup,0x1e1,0,None)
        count = inj.api(inj.u,"GetMenuItemCount",c.c_int,inj.P)(hmenu)
        label = c.create_unicode_buffer(64)
        inj.api(inj.u,"GetMenuStringW",c.c_int,inj.P,w.UINT,w.LPWSTR,c.c_int,w.UINT)(hmenu,count-1,label,64,0x400)
        assert label.value=="退出", "末项不是退出"
        rect = w.RECT()
        assert inj.api(inj.u,"GetMenuItemRect",w.BOOL,inj.P,inj.P,w.UINT,inj.P)(None,hmenu,count-1,c.byref(rect))
        point = w.POINT((rect.left+rect.right)//2,(rect.top+rect.bottom)//2)
        at = inj.api(inj.u,"WindowFromPoint",inj.P,w.POINT)
        assert at(point) == popup,"退出项被其他窗口遮挡"
        original = w.POINT()
        inj.u.GetCursorPos(c.byref(original))
        try:
            inj.u.SetCursorPos(point.x,point.y)
            assert at(point)==popup
            inj.u.mouse_event(2,0,0,0,0)
            inj.u.mouse_event(4,0,0,0,0)
        finally:
            inj.u.SetCursorPos(original.x,original.y)
        assert proc.wait(5)==0
        print("PASS exit via tray menu",flush=True)
        assert elapsed < 3,"托盘启动超过三秒"
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait()


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
