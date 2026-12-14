"""仅对测试脚本启动的独立 Chrome 进程发送输入。"""
import ctypes as c
from ctypes import wintypes as w
import sys
import time
from dataclasses import replace
from voiceflow import injector as inj
from voiceflow.config import Config

pid = int(sys.argv[1])
hwnds = []
@c.WINFUNCTYPE(w.BOOL,inj.P,inj.P)
def visit(hwnd, extra):
    owner = w.DWORD()
    inj.thread_id(hwnd,c.byref(owner))
    klass = c.create_unicode_buffer(128)
    inj.u.GetClassNameW(c.c_void_p(hwnd),klass,128)
    if owner.value == pid and klass.value.startswith("Chrome_WidgetWin") and inj.u.IsWindowVisible(c.c_void_p(hwnd)):
        hwnds.append(hwnd)
    return True
inj.api(inj.u,"EnumWindows",w.BOOL,inj.P,inj.P)(visit,None)
assert hwnds,"Chrome 测试窗口不存在"
hwnd = hwnds[0]
inj.api(inj.u,"ShowWindow",w.BOOL,inj.P,c.c_int)(hwnd,9)
attach = inj.api(inj.u,"AttachThreadInput",w.BOOL,w.DWORD,w.DWORD,w.BOOL)
tid = inj.k.GetCurrentThreadId()
front = inj.thread_id(inj.foreground(),None)
linked = front != tid and attach(tid,front,True)
try:
    inj.api(inj.u,"SetForegroundWindow",w.BOOL,inj.P)(hwnd)
finally:
    if linked:
        attach(tid,front,False)
time.sleep(.2)
assert inj.focus()[0] == hwnd, "焦点不在测试 Chrome"
if sys.argv[2] == "address":
    inj.send([(17,0,0),(76,0,0),(76,0,2),(17,0,2)])
    time.sleep(.15)
assert inj.focus()[0] == hwnd
inj.inject("你好今天天气不错",replace(Config(), output_mode="unicode"))
