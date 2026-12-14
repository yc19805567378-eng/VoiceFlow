import ctypes
import threading
import keyboard

MODS = {"ctrl": 2, "shift": 4, "alt": 1, "windows": 8}
NAMES = {"space": 32, "tab": 9, "enter": 13, "esc": 27, "backspace": 8,
         "home": 36, "end": 35, "insert": 45, "delete": 46,
         "left": 37, "up": 38, "right": 39, "down": 40}
NAMES.update({f"f{i}": 111+i for i in range(1,25)})


def parse(combo):
    parts = combo.lower().split("+")
    main = [p for p in parts if p not in MODS]
    if len(main) != 1 or len(set(parts)) != len(parts):
        raise ValueError("请使用一个主键与 Ctrl、Shift、Alt 或 Windows 的组合")
    name = main[0]
    vk = NAMES.get(name) or (ord(name.upper()) if len(name)==1 and name.isascii() and name.isalnum() else 0)
    if not vk:
        raise ValueError("主键支持字母、数字、F 键、空格及导航键")
    return sum(MODS[p] for p in parts if p in MODS), vk, name


class Hotkey:
    def __init__(self, toggle):
        self.toggle = toggle
        self.remove = None
        self.release = None
        self.combo = None
        self.recording = False
        self.lock = threading.Lock()

    def bind(self, combo):
        if self.combo == combo:
            return
        flags, vk, main = parse(combo)
        user = ctypes.windll.user32
        if not user.RegisterHotKey(None, 0x51ab, flags, vk):
            raise ValueError(f"快捷键 {combo} 被占用或为系统保留，请换一个组合")
        user.UnregisterHotKey(None, 0x51ab)
        down = False

        def press():
            nonlocal down
            with self.lock:
                if not down and self.combo == combo and not self.recording:
                    down = True
                    self.toggle()

        scan_codes = keyboard.key_to_scan_codes(main)

        def released(event):
            nonlocal down
            if event.scan_code in scan_codes:
                with self.lock:
                    down = False

        # 同一主键改修饰键时，使用独立回调句柄，避免按键名覆盖旧钩子。
        new_release = keyboard.on_release(released)
        try:
            new_remove = keyboard.add_hotkey(combo, press)
        except Exception:
            new_release()
            raise
        self.close()
        self.combo = combo
        self.remove, self.release = new_remove, new_release

    def close(self):
        if self.remove:
            self.remove()
            self.release()
        self.remove = self.release = self.combo = None
