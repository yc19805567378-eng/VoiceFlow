import logging
import os
import queue
import sys
import threading
import winreg
import time
from datetime import datetime
from collections import deque
from dataclasses import replace

from .config import save
from .lexicon import Lexicon
from .industry import IndustryPacks
from .hotkey import Hotkey
from .models import scan, choose
from .asr.worker import Worker
from .asr.routing import RoutedASR, supports_cuda


def startup(enabled):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
        if enabled:
            if getattr(sys, "frozen", False):
                command = f'"{sys.executable}"'
            else:
                from pathlib import Path
                command = f'"{Path(sys.executable).with_name("pythonw.exe")}" "{Path(__file__).resolve().parents[2] / "launch.py"}"'
            winreg.SetValueEx(key, "VoiceFlow", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "VoiceFlow")
            except FileNotFoundError:
                pass


class Controller:
    def __init__(self, base, path, cfg):
        self.base, self.path, self.cfg = base, path, cfg
        self.events = queue.Queue()
        self.commands, self.asr, self.output = (queue.Queue() for _ in range(3))
        self.hotkey = Hotkey(lambda: self.post("toggle"))
        self.hud_key = Hotkey(self.toggle_ball)
        self.catalog = []
        self.engine = self.model = self.capture = None
        self.loading = self.working = False
        self.problem = ""
        self.pending = deque(maxlen=50)
        self.history = deque(maxlen=50)
        self.lexicon_path = path.with_name('lexicon.json')
        self.lexicon = Lexicon()
        self.industry = IndustryPacks(path.with_name('industry'))
        self.feedback = None
        self.session = self.sequence = 0

    def toggle_ball(self):
        if not self.hotkey.recording:
            self.events.put(('toggle_ball', None))

    def bind_hud_key(self):
        if set(self.cfg.hotkey.lower().split('+')) == {'ctrl', 'alt', 'h'}:
            self.hud_key.close()
            return
        try:
            self.hud_key.bind('ctrl+alt+h')
        except Exception as exc:
            self.notify(f'悬浮球快捷键不可用，可从托盘切换。{exc}')

    def start(self):
        from .feedback import FeedbackPlayer
        self.feedback = FeedbackPlayer(self.cfg.feedback, self.notify, self.suppress_feedback)
        for target in (self.recognize, self.deliver, self.command_loop):
            threading.Thread(target=target, daemon=True).start()
        self.post("init")

    def post(self, command, value=None):
        self.commands.put((command, value))

    def suppress_feedback(self, ms):
        capture = self.capture
        if capture:
            capture.suppress_vad_for(ms)

    def sound(self, name, wait=False):
        if self.feedback:
            self.feedback.play(name, wait=wait)

    def notify(self, message, error=False):
        if error:
            self.events.put(("error", message))
            self.post("error_sound")
            self.problem = message
            logging.error("%s", message)
        self.events.put(("notice", message))
        self.events.put(("refresh", None))

    @property
    def state(self):
        if self.loading:
            return "加载模型"
        if self.capture:
            return "监听中"
        if self.working:
            return "识别中"
        return "错误" if self.problem else "待机"

    def refresh_models(self):
        self.catalog, issues = scan(self.base/"models")
        for issue in issues:
            self.notify(issue, True)
        self.events.put(("refresh", None))

    def apply(self, cfg, *, force_reload=False):
        cfg.validate()
        candidate = choose(self.catalog, cfg.model)
        if cfg.model and (not candidate or candidate.key != cfg.model):
            raise ValueError("所选模型已移除，请重新扫描")
        reload_model = (force_reload or candidate != self.model or self.engine is None or not self.engine.alive or any(
            getattr(cfg, k) != getattr(self.cfg, k) for k in ("threads","itn","language","qwen_device")))
        fresh = None
        old = self.cfg
        try:
            if reload_model and candidate:
                self.stop_capture()
                self.asr.join()
                self.output.join()
                self.loading = True
                self.events.put(("refresh", None))
                started = time.monotonic()
                logging.info('正在加载 %s · %s', candidate.label, cfg.qwen_device)
                if isinstance(self.engine, RoutedASR):
                    self.engine.yield_gpu()
                if supports_cuda(candidate) and cfg.qwen_device == 'auto':
                    fresh = RoutedASR(candidate, cfg, lambda: self.events.put(('refresh', None)))
                else:
                    fresh = Worker(candidate, cfg)
                logging.info('模型就绪 %s · %s · %.2f 秒', candidate.label,
                             getattr(fresh, 'status', 'CPU'), time.monotonic() - started)
                cfg = replace(cfg, model=candidate.key)
            self.hotkey.bind(cfg.hotkey)
            if cfg.autostart != old.autostart:
                startup(cfg.autostart)
            save(self.path, cfg)
        except Exception:
            if fresh:
                fresh.close()
            if self.hotkey.combo and self.hotkey.combo != old.hotkey:
                self.hotkey.bind(old.hotkey)
            if old.autostart != cfg.autostart:
                startup(old.autostart)
            raise
        else:
            self.cfg = cfg
            if cfg.hotkey != old.hotkey:
                self.bind_hud_key()
            if self.feedback:
                self.feedback.update(cfg.feedback)
            if fresh:
                self.sound("model_loaded")
                previous = self.engine
                self.engine, self.model = fresh, candidate
                if previous:
                    previous.close()
            self.problem = ""
        finally:
            self.loading = False
            self.events.put(("refresh", None))

    def stop_capture(self):
        if self.capture:
            try:
                self.capture.stop()
            finally:
                self.capture = None
                self.events.put(("refresh", None))
                self.sound("stop")

    def submit(self, pcm):
        self.sequence += 1
        self.asr.put((self.session, self.sequence, pcm, self.engine, self.cfg, time.time(), time.monotonic()))
        if self.working:
            self.events.put(('refresh', None))

    @property
    def waiting_sentences(self):
        return self.asr.qsize()

    def toggle(self):
        if self.capture:
            self.stop_capture()
            return
        if self.engine and not self.engine.alive:
            self.apply(self.cfg, force_reload=True)
        if not self.engine:
            self.events.put(("settings", None))
            self.notify("尚无可用模型，请打开 models 文件夹添加模型，然后重新扫描。", True)
            return
        from .audio import Capture
        self.problem = ""
        self.session += 1
        self.sequence = 0
        mic = Capture(self.cfg, self.submit, lambda m: self.notify(m, True))
        try:
            self.sound("start", wait=True)
            mic.start()
        except Exception as exc:
            raise RuntimeError(f"无法打开麦克风，请检查设备和 Windows 麦克风权限。{exc}") from exc
        self.capture = mic
        self.events.put(("refresh", None))


    def recognize(self):
        while True:
            session, seq, pcm, engine, cfg, ended, queued = self.asr.get()
            self.working = True
            self.events.put(("refresh", None))
            try:
                book = self.lexicon
                hints = ()
                if self.model and self.model.kind == 'qwen3-asr' and book.contextual:
                    recent = (entry['text'] for entry in reversed(list(self.history)[-3:])
                              if entry['id'].startswith(f'{session}/'))
                    hints = self.industry.hints(book, recent)
                if hints:
                    original = engine.decode(pcm, hints=hints)
                else:
                    original = engine.decode(pcm)
                text = book.correct(original) if original else ''
                if text:
                    duration = round(len(pcm)/32)
                    entry = dict(id=f"{session}/{seq}", started_at=datetime.fromtimestamp(ended-duration/1000).isoformat(timespec="seconds"),
                                 duration_ms=duration, latency_ms=round((time.monotonic()-queued)*1000),
                                 model_id=cfg.model, text=text, original=original, injected=False, error="")
                    self.history.append(entry)
                    self.events.put(("final", entry.copy()))
                    self.output.put((entry, cfg))
            except Exception as exc:
                self.notify(f"第 {session}/{seq} 句识别失败。{exc}", True)
            finally:
                self.working = False
                self.asr.task_done()
                self.events.put(("refresh", None))

    def deliver(self):
        from .injector import inject, clipboard, write_text, seq_cb, snapshot
        while True:
            entry, cfg = self.output.get()
            text = entry["text"]
            error = ""
            initial = seq_cb()
            try:
                inject(text, cfg)
                self.sound("sentence")
            except Exception as exc:
                error = str(exc)
                self.pending.append(text)
                detail = "可从托盘复制待上屏文本"
                try:
                    with clipboard():
                        safe, current = snapshot()
                        if safe and (seq_cb() == initial or current == text):
                            write_text(text)
                            detail = "转写已留在剪贴板，可手动 Ctrl+V"
                except Exception:
                    pass
                self.notify(f"第 {entry['id']} 句上屏异常。{exc}。{detail}", True)
            finally:
                entry["injected"] = not error
                entry["error"] = error
                self.events.put(("delivered", (entry["id"], not error, error)))
                self.output.task_done()

    def command_loop(self):
        while True:
            command, value = self.commands.get()
            try:
                if command == "init":
                    try:
                        self.lexicon = Lexicon.read(self.lexicon_path)
                    except (OSError, ValueError):
                        self.notify('个人词库读取失败，已停用纠错。请检查 lexicon.json。', True)
                    self.bind_hud_key()
                    try:
                        self.hotkey.bind(self.cfg.hotkey)
                    except Exception as exc:
                        self.notify(str(exc), True)
                    self.refresh_models()
                    model = choose(self.catalog, self.cfg.model)
                    if model:
                        self.apply(replace(self.cfg, model=model.key))
                    else:
                        self.notify("未发现离线模型，请从托盘打开 models 文件夹，添加后重新扫描。")
                elif command == 'reload':
                    self.refresh_models()
                    if not self.catalog:
                        raise ValueError('未发现可用模型，请检查 models 文件夹和模型文件是否完整。')
                    self.apply(self.cfg, force_reload=True)
                    self.notify(f'已重新加载 {self.model.label}')
                elif command == "rescan":
                    self.refresh_models()
                    if (not self.engine or not self.engine.alive) and self.catalog:
                        self.apply(replace(self.cfg, model=choose(self.catalog, self.cfg.model).key))
                elif command == "toggle":
                    self.toggle()
                elif command == "apply":
                    self.apply(value)
                    self.events.put(("saved", None))
                elif command == "model":
                    self.apply(replace(self.cfg, model=value))
                elif command == "copy" and self.pending:
                    from .injector import clipboard, write_text
                    with clipboard():
                        write_text(self.pending[0])
                    self.pending.popleft()
                    self.notify("已复制最早一条待上屏文本")
                elif command == "hud_position":
                    cfg = replace(self.cfg, hud=replace(self.cfg.hud, x=value[0], y=value[1]))
                    save(self.path,cfg)
                    self.cfg = cfg
                    self.events.put(("refresh", None))
                elif command == "history_entry":
                    if not any(item["id"] == value["id"] for item in self.history):
                        self.history.append(value)
                elif command == "clear_history":
                    self.history.clear()
                    self.events.put(('history_cleared', None))
                elif command == "copy_history":
                    from .injector import clipboard, write_text
                    with clipboard():
                        write_text(value)
                elif command == "redeliver":
                    self.sequence += 1
                    self.output.put((dict(id=f"manual/{self.sequence}",text=value), self.cfg))
                elif command == "error_sound":
                    if self.capture is None:
                        self.sound("error")
                elif command in ('exit', 'restart'):
                    self.hud_key.close()
                    self.hotkey.close()
                    self.stop_capture()
                    self.asr.join()
                    self.output.join()
                    if self.engine:
                        self.engine.close()
                    if self.feedback:
                        self.feedback.close()
                    self.events.put(('quit', command == 'restart'))
                    return
            except Exception as exc:
                self.notify(str(exc), True)
                if command == "apply":
                    self.events.put(("save_failed", str(exc)))
