import ctypes
import logging
from logging.handlers import RotatingFileHandler
import os
import subprocess
import sys
from .config import Config, home, read, storage


def main():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k.CreateMutexW(None, 0, r"Local\VoiceFlow.OfflineInput.Singleton")
    if not handle or ctypes.get_last_error() == 183:
        if handle:
            k.CloseHandle(handle)
        return
    from PySide6.QtCore import QObject, Qt, Signal, Slot
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication
    from .hud import Hud
    from .controller import Controller
    from .tray import Tray
    from .settings import Settings
    from .lexicon_ui import LexiconDialog
    from .industry_ui import PackUpdater
    base = home()
    data = storage(base)
    path = data / "config.json"
    logdir = data / "logs"
    logdir.mkdir(exist_ok=True)
    handler = RotatingFileHandler(logdir/"voiceflow.log", maxBytes=512*1024, backupCount=3, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s")
    problem = None
    try:
        if data != base and not path.exists() and (base/"config.json").is_file():
            from .config import save
            save(path, read(base/"config.json"))
        cfg = read(path)
    except (OSError, ValueError, TypeError) as exc:
        cfg = Config()
        problem = f"配置文件无法读取，已使用默认设置。请检查配置：{type(exc).__name__}"
    try:
        (base / "models").mkdir(exist_ok=True)
    except OSError:
        problem = "无法创建模型目录，请在程序目录手动创建 models 文件夹"
    gui = QApplication(sys.argv[:1])
    gui.setQuitOnLastWindowClosed(False)
    gui.setApplicationName("VoiceFlow")
    gui.setFont(QFont("Microsoft YaHei UI", 10))
    app = Controller(base, path, cfg)
    app.pack_updater = PackUpdater(app.industry)
    restart = False

    class Bridge(QObject):
        received = Signal(str, object)

        def put(self, item):
            self.received.emit(*item)

        @Slot(str, object)
        def dispatch(self, command, value):
            nonlocal view, restart, lexicon_view
            try:
                if command == "refresh":
                    tray.refresh()
                    if hud.config != app.cfg:
                        hud.refresh_config(app.cfg)
                    if hud.mode == "result" and hud.hide_timer.isActive():
                        return
                    state = "recognizing" if app.working else "listening" if app.capture else "error" if app.problem else "idle"
                    if state != hud.mode:
                        hud.set_state(state, app.problem)
                elif command == 'toggle_ball':
                    hud.toggle_ball()
                elif command == 'lexicon':
                    if lexicon_view is None:
                        lexicon_view = LexiconDialog(app, hud)
                    lexicon_view.open_book()
                elif command == "settings":
                    if view is None:
                        view = Settings(app)
                    view.open_settings()
                elif command in ("saved", "save_failed") and view:
                    view.complete(value)
                elif command == "notice" and app.cfg.notifications:
                    tray.icon.showMessage("VoiceFlow", value)
                elif command == "error":
                    hud.set_state("error", value)
                elif command == "final":
                    hud.add_entry(value)
                    if lexicon_view and lexicon_view.isVisible():
                        lexicon_view.refresh_candidates()
                    hud.show_result(value["text"])
                elif command == 'history_cleared' and lexicon_view:
                    lexicon_view.refresh_candidates()
                elif command == "delivered":
                    hud.delivery(*value)
                elif command in ("folder", "config", "logs"):
                    os.startfile(str({"folder":base/"models","config":path,"logs":logdir}[command]))
                elif command == "quit":
                    restart = bool(value)
                    tray.icon.hide()
                    hud.hide()
                    gui.quit()
            except Exception:
                logging.exception("界面操作失败 %s", command)

    bridge = Bridge()
    bridge.received.connect(bridge.dispatch, Qt.ConnectionType.QueuedConnection)
    app.events = bridge
    tray = Tray(app)
    logging.info("托盘已显示")
    hud = Hud(app,cfg)
    view = None
    lexicon_view = None
    app.start()
    if problem:
        app.notify(problem,True)
    try:
        gui.exec()
    finally:
        k.CloseHandle(handle)
    if restart:
        command = [sys.executable]
        if not getattr(sys, 'frozen', False):
            command.append(os.path.abspath(sys.argv[0]))
        try:
            subprocess.Popen(command, cwd=base, env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1'))
        except OSError:
            logging.exception('重启失败')
            ctypes.windll.user32.MessageBoxW(None, '重启失败，请重新打开 VoiceFlow。', 'VoiceFlow', 16)
