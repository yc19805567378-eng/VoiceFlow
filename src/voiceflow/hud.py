import ctypes
import logging
import os
import time
from collections import deque
from dataclasses import dataclass, replace

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


@dataclass
class HistoryEntry:
    id: str
    started_at: str
    duration_ms: int
    latency_ms: int
    model_id: str | None
    text: str
    injected: bool
    error: str = ""
    original: str = ''


class MicrophoneGlyph(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(22, 24)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#CFE5FF"), 1.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRect(8, 2, 7, 13), 3, 3)
        painter.drawArc(QRect(4, 7, 15, 14), 180 * 16, 180 * 16)
        painter.drawLine(11, 21, 11, 24)
        painter.drawLine(7, 24, 15, 24)


class Waveform(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.phase = 0
        self.setFixedSize(72, 28)

    def advance(self):
        self.phase = (self.phase + 1) % 5
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        heights = (7, 13, 19, 12, 8)
        color = QColor("#60A5FA")
        for index, height in enumerate(heights):
            active = (index + self.phase) % 5
            size = max(5, height if active else height // 2)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color if active else QColor(96, 165, 250, 110))
            x = 8 + index * 13
            painter.drawRoundedRect(QRect(x, (28 - size) // 2, 5, size), 2, 2)


class Hud(QWidget):
    def __init__(self, app, config):
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        super().__init__(None, flags)
        self.app = app
        self.setObjectName("voiceflowHud")
        self.config = config
        self.setProperty("noactivate", True)
        self.entries = deque(maxlen=50)
        self.history_details = {}
        self.mode = "idle"
        self.started = None
        self.drag_offset = None
        self.drag_start = None
        self.fold = None
        self.tint = '#64748B'
        self.fullscreen_hidden = False
        self.pending_state = None
        self.preferred_position = None
        self._blur_applied = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWindowTitle("VoiceFlow")
        self.setMinimumSize(10, 44)
        self.setMaximumWidth(620)
        self.setWindowOpacity(config.hud.opacity)

        self._build()

        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self._update_elapsed)
        self.wave_timer = QTimer(self)
        self.wave_timer.setInterval(33)
        self.wave_timer.timeout.connect(self.wave.advance)
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self._finish_result)
        self.fullscreen_timer = QTimer(self)
        self.fullscreen_timer.setInterval(500)
        self.fullscreen_timer.timeout.connect(self._check_fullscreen)
        self._apply_native_styles()
        self.refresh_config(config)

    def _build(self):
        root = QVBoxLayout(self)
        root.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        self.surface = QFrame(self)
        self.surface.setObjectName("surface")
        layout = QVBoxLayout(self.surface)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(7)
        root.addWidget(self.surface)

        header = QHBoxLayout()
        header.setSpacing(5)
        self.mic = MicrophoneGlyph(self.surface)
        header.addWidget(self.mic)
        self.dot = QLabel("●", self.surface)
        self.dot.setStyleSheet("color:#94A3B8; font-size:11px")
        header.addWidget(self.dot)
        self.state_label = QLabel("待机", self.surface)
        self.state_label.setObjectName("state")
        header.addWidget(self.state_label)
        header.addStretch(1)
        self.hotkey_label = QLabel(self.config.hotkey, self.surface)
        self.hotkey_label.setObjectName("muted")
        header.addWidget(self.hotkey_label)
        self.elapsed = QLabel("", self.surface)
        self.elapsed.setObjectName("muted")
        self.elapsed.setMinimumWidth(42)
        self.elapsed.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.elapsed)
        self.history_toggle = QPushButton("历史", self.surface)
        self.history_toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.history_toggle.clicked.connect(self.toggle_history)
        header.addWidget(self.history_toggle)
        collapse = QPushButton('−', self.surface)
        collapse.setFixedSize(26, 26)
        collapse.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        collapse.setAccessibleName('缩为悬浮球')
        collapse.setToolTip('缩为悬浮球  Ctrl+Alt+H')
        collapse.clicked.connect(self.toggle_ball)
        header.addWidget(collapse)
        layout.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.message = QLabel("按快捷键开始语音输入", self.surface)
        self.message.setObjectName("body")
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        self.message.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        body.addWidget(self.message, 1)
        self.wave = Waveform(self.surface)
        self.wave.hide()
        body.addWidget(self.wave, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(body)

        self.progress = QProgressBar(self.surface)
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)

        self.history_frame = QFrame(self)
        self.history_frame.setObjectName("history")
        history_layout = QVBoxLayout(self.history_frame)
        history_layout.setContentsMargins(12, 10, 12, 10)
        history_layout.setSpacing(6)
        history_header = QHBoxLayout()
        title = QLabel("最近识别", self.history_frame)
        title.setObjectName("state")
        history_header.addWidget(title)
        history_header.addStretch(1)
        clear = QPushButton("清空", self.history_frame)
        clear.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        clear.clicked.connect(self.clear_history)
        history_header.addWidget(clear)
        history_layout.addLayout(history_header)
        self.history_scroll = QScrollArea(self.history_frame)
        self.history_scroll.setWidgetResizable(True)
        self.history_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.history_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.history_content = QWidget(self.history_scroll)
        self.history_rows = QVBoxLayout(self.history_content)
        self.history_rows.setSizeConstraint(QLayout.SizeConstraint.SetMinAndMaxSize)
        self.history_rows.setContentsMargins(0, 0, 0, 0)
        self.history_rows.setSpacing(4)
        self.history_rows.addStretch(1)
        self.history_scroll.setWidget(self.history_content)
        self.history_scroll.setMaximumHeight(250)
        history_layout.addWidget(self.history_scroll)
        root.addWidget(self.history_frame)
        self.history_frame.hide()

    def _apply_theme(self):
        theme = self.config.hud.theme
        if theme == "system":
            theme = "light" if self.palette().color(QPalette.ColorRole.Window).lightness() > 128 else "dark"
        if theme == "light":
            surface = "rgba(248,250,252,245)"
            border = "rgba(51,65,85,40)"
            text, muted = "#172536", "#526273"
            button, hover = "rgba(15,23,42,10)", "rgba(15,23,42,18)"
        else:
            surface = "rgba(18,21,28,210)"
            border = "rgba(255,255,255,26)"
            text, muted = "#F4F7FB", "#94A3B8"
            button, hover = "rgba(255,255,255,12)", "rgba(255,255,255,25)"
        self.setStyleSheet(f"""
            QWidget#surface {{ background:{surface}; border:1px solid {border}; border-radius:20px; }}
            QLabel {{ color:{text}; background:transparent; border:0; }}
            QLabel#muted {{ color:{muted}; }}
            QLabel#state {{ color:{text}; font-size:12px; font-weight:600; }}
            QLabel#body {{ color:{text}; font-size:15px; }}
            QLabel#historyText {{ color:{text}; font-size:14px; }}
            QScrollArea, QScrollArea QWidget {{ background:transparent; }}
            QFrame#history QPushButton {{ background:{button}; padding:3px 7px; font-size:12px; }}
            QFrame#history QPushButton:hover {{ background:{hover}; }}
            QFrame#history QLabel#muted {{ font-size:11px; }}
            QProgressBar {{ height:2px; border:0; background:{button}; border-radius:1px; }}
            QProgressBar::chunk {{ background:#60A5FA; border-radius:1px; }}
            QPushButton {{ color:{text}; background:{button}; border:1px solid {border}; border-radius:8px; padding:4px 8px; }}
            QPushButton:hover {{ background:{hover}; }}
            QPushButton:focus {{ outline:none; }}
            QFrame#history {{ background:{surface}; border:1px solid {border}; border-radius:16px; }}
        """)

    def _apply_native_styles(self):
        if os.name != "nt":
            return
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            get_long = user32.GetWindowLongPtrW
            set_long = user32.SetWindowLongPtrW
            get_long.argtypes = (ctypes.c_void_p, ctypes.c_int)
            get_long.restype = ctypes.c_ssize_t
            set_long.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t)
            set_long.restype = ctypes.c_ssize_t
            ex_style = get_long(hwnd, -20)
            ex_style |= 0x08000000 | 0x00000080  # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
            if self.config.hud.mouse_passthrough:
                ex_style |= 0x00000020  # WS_EX_TRANSPARENT
            else:
                ex_style &= ~0x00000020
            set_long(hwnd, -20, ex_style)
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0010 | 0x0002 | 0x0001 | 0x0020)
        except Exception:
            logging.exception("设置悬浮窗 Windows 窗口样式失败")
        self._apply_blur()
        self._apply_window_corner_preference(hwnd)
        self._apply_capture_exclusion()

    @staticmethod
    def _apply_window_corner_preference(hwnd):
        try:
            preference = ctypes.c_int(2)  # DWMWCP_ROUND on Windows 11
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 33, ctypes.byref(preference), ctypes.sizeof(preference)
            )
        except Exception:
            logging.debug("系统圆角属性不可用，使用 Qt 透明圆角", exc_info=True)

    def _apply_blur(self):
        if os.name != "nt" or not self.config.hud.blur:
            self._blur_applied = False
            return
        try:
            hwnd = int(self.winId())
            # Win11 uses the documented DWM system backdrop attribute.
            backdrop = ctypes.c_int(3)  # DWMSBT_TRANSIENTWINDOW
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop)
            )
            self._blur_applied = result == 0
            if not self._blur_applied:
                logging.debug("系统背景模糊不可用，使用 Qt 半透明背景")
        except Exception:
            self._blur_applied = False
            logging.debug("DWM 背景模糊不可用，使用 Qt 半透明背景", exc_info=True)

    def _apply_capture_exclusion(self):
        if os.name != "nt":
            return
        try:
            affinity = 0x00000011 if self.config.hud.exclude_capture else 0x00000000
            ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), affinity)
        except Exception:
            logging.warning("设置悬浮窗屏幕捕获隐藏失败", exc_info=True)

    def refresh_config(self, config):
        old = self.config
        positioned = replace(old.hud, x=config.hud.x, y=config.hud.y)
        if old.hud != positioned and replace(old, hud=positioned) == config:
            # Drag release already positioned the native window.
            self.config = config
            return
        self.config = config
        self._apply_theme()
        self.hotkey_label.setText(config.hotkey)
        self.setWindowOpacity(config.hud.opacity)
        self._set_compact(self.mode == "idle")
        self._apply_native_styles()
        if config.hud.hide_fullscreen:
            self.fullscreen_timer.start()
        else:
            self.fullscreen_timer.stop()
            self.fullscreen_hidden = False
        if config.hud.history_visible and not self.fold:
            self.show_history()
        else:
            self.history_frame.hide()
            self.history_toggle.setText("历史")
        if config.hud.enabled:
            if self.preferred_position is None or (old.hud.x, old.hud.y) != (config.hud.x, config.hud.y):
                self._place_initial()
            self._set_compact(self.mode == 'idle')
            self.setVisible(not self.fullscreen_hidden)
            self._apply_native_styles()
        else:
            self.hide()

    def _place_initial(self):
        if self.config.hud.x is not None and self.config.hud.y is not None:
            point = QPoint(self.config.hud.x, self.config.hud.y)
            screen = QGuiApplication.screenAt(point) or self._primary_screen()
            self.preferred_position = point
            self._move_inside_screen(screen, point)
            return
        screen = self._primary_screen()
        if screen:
            area = screen.availableGeometry()
            self.preferred_position = QPoint(area.center().x() - self.width() // 2, area.bottom() - self.height() - 28)
            self._move_inside_screen(screen, self.preferred_position)

    @staticmethod
    def _primary_screen():
        return QGuiApplication.primaryScreen()

    def _move_inside_screen(self, screen, point):
        if not screen:
            return
        area = screen.availableGeometry().adjusted(12, 12, -12, -12)
        x = min(max(point.x(), area.left()), area.right() - self.width())
        y = min(max(point.y(), area.top()), area.bottom() - self.height())
        self.move(x, y)

    def _check_fullscreen(self):
        if os.name != "nt" or not self.config.hud.enabled or not self.config.hud.hide_fullscreen:
            return
        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            if not hwnd or hwnd == int(self.winId()):
                return
            rect = (ctypes.c_long * 4)()
            if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return
            left, top, right, bottom = rect
            fullscreen = False
            for screen in __import__("PySide6.QtGui", fromlist=["QGuiApplication"]).QGuiApplication.screens():
                scale = max(1.0, screen.devicePixelRatio())
                area = screen.geometry()
                if (
                    abs(left / scale - area.left()) <= 2
                    and abs(top / scale - area.top()) <= 2
                    and abs(right / scale - area.right()) <= 2
                    and abs(bottom / scale - area.bottom()) <= 2
                ):
                    fullscreen = True
                    break
            self.fullscreen_hidden = fullscreen
            if fullscreen:
                self.hide()
            elif self.config.hud.enabled and not self.isVisible():
                self.show()
                self._apply_native_styles()
        except Exception:
            logging.debug("全屏检测失败", exc_info=True)

    def set_state(self, state, message=None):
        if self.drag_offset is not None:
            self.pending_state = (state, message)
            return
        self.mode = state
        self.hide_timer.stop()
        labels = {
            "idle": ("待机", "按快捷键开始语音输入", "#94A3B8"),
            "listening": ("正在聆听", "可直接说话，停顿后自动识别", "#F87171"),
            "recognizing": ("正在识别", "正在处理刚才的语音", "#60A5FA"),
            "result": ("识别完成", message or "", "#4ADE80"),
            "error": ("需要处理", message or "请查看托盘提示", "#FBBF24"),
        }
        title, text, color = labels.get(state, labels["idle"])
        self.tint = color
        self.state_label.setText(title)
        self.message.setText(text)
        self.dot.setStyleSheet(f"color:{color}; font-size:11px")
        self.wave.setVisible(state == "listening")
        self.progress.setVisible(state == "recognizing")
        if state == "listening":
            if self.started is None:
                self.started = time.monotonic()
            self.timer.start()
            if not self.config.reduce_motion:
                self.wave_timer.start()
        else:
            if state != "recognizing":
                self.started = None
            self.timer.stop()
            self.wave_timer.stop()
            self.elapsed.setText("")
        self._set_compact(state == "idle")
        if state == "result":
            self.hide_timer.start(self.config.hud.auto_hide_ms)
        if self.config.hud.enabled and not self.fullscreen_hidden and not self.isVisible():
            self.show()
            self._apply_native_styles()

    def show_result(self, text):
        self.set_state("result", text)

    def _finish_result(self):
        next_state = "listening" if self.app.capture else "idle"
        self.set_state(next_state)
        if next_state == "idle" and not self.entries:
            self.hide()

    def toggle_ball(self):
        if not self.config.hud.enabled or self.drag_offset is not None:
            return
        self._fold(None if self.fold else 'ball')

    def _fold(self, mode):
        self.fold = mode
        self.surface.setVisible(mode is None)
        self.history_frame.hide()
        self.history_toggle.setText('历史')
        self.setToolTip('展开录音栏  Ctrl+Alt+H' if mode else '')
        self.setCursor(Qt.CursorShape.PointingHandCursor if mode else Qt.CursorShape.ArrowCursor)
        if not mode and self.config.hud.history_visible:
            self.show_history()
        else:
            self._set_compact(self.mode == 'idle')
        self.update()

    def paintEvent(self, event):
        if not self.fold:
            return super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.tint))
        if self.fold != 'ball':
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
            painter.drawRoundedRect(QRect(2, 3, 6, 38), 3, 3)
            return
        painter.setBrush(QColor('#233047'))
        painter.drawEllipse(QRect(1, 1, 42, 42))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor('#F1F5F9') if self.mode == 'idle' else QColor(self.tint), 2))
        painter.drawRoundedRect(QRect(18, 10, 8, 15), 4, 4)
        painter.drawArc(QRect(14, 13, 16, 16), 180 * 16, 180 * 16)
        painter.drawLine(22, 29, 22, 34)
        painter.drawLine(18, 34, 26, 34)

    def _set_compact(self, compact):
        if self.fold:
            self.update()
            if self.drag_offset is not None:
                return
            point = self.preferred_position or self.pos()
            area = (QGuiApplication.screenAt(point) or self.screen()).availableGeometry()
            width = 44 if self.fold == 'ball' else 10
            x = max(area.left(), min(point.x(), area.right() - width + 1))
            if self.fold == 'left':
                x = area.left()
            elif self.fold == 'right':
                x = area.right() - width + 1
            y = max(area.top(), min(point.y(), area.bottom() - 43))
            self.setGeometry(x, y, width, 44)
            return
        width = 300 if compact else 560
        point = self.preferred_position or self.pos()
        screen = QGuiApplication.screenAt(point) or self.screen()
        area = screen.availableGeometry().adjusted(12, 12, -12, -12)
        bar = max(84 if compact else 108, self.surface.heightForWidth(width),
                  self.surface.minimumSizeHint().height())
        bar = min(bar, area.height())
        x = max(area.left(), min(point.x(), area.right() - width))
        y = max(area.top(), min(point.y(), area.bottom() - bar))
        self.surface.setFixedHeight(bar)
        height = bar
        if not self.history_frame.isHidden():
            above = y - area.top()
            below = area.bottom() - y - bar
            gap = self.layout().spacing()
            panel = min(304, max(0, max(above, below) - gap))
            self.history_frame.setFixedHeight(panel)
            height += panel + gap
            if above > below:
                self.layout().setDirection(QVBoxLayout.Direction.BottomToTop)
                y -= panel + gap
            else:
                self.layout().setDirection(QVBoxLayout.Direction.TopToBottom)
        self.setGeometry(x, y, width, height)
        self.layout().activate()

    def _update_elapsed(self):
        if self.started is not None:
            seconds = int(time.monotonic() - self.started)
            self.elapsed.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")

    def add_entry(self, entry):
        if isinstance(entry, dict):
            entry = HistoryEntry(**entry)
        self.entries.append(entry)
        self.app.post("history_entry", entry.__dict__ if isinstance(entry, HistoryEntry) else entry)
        if not self.history_frame.isHidden():
            self._render_history()

    @staticmethod
    def _update_details(details, entry):
        status = '已上屏' if entry.injected else '上屏失败' if entry.error else '待上屏'
        details.setText(f'{entry.latency_ms} ms · {status}')
        details.setToolTip(entry.error)

    def _render_history(self):
        self.history_details.clear()
        while self.history_rows.count() > 1:
            item = self.history_rows.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        for entry in reversed(list(self.entries)[-5:]):
            row = QWidget(self.history_content)
            layout = QVBoxLayout(row)
            layout.setContentsMargins(4, 6, 4, 7)
            layout.setSpacing(6)
            text = QLabel(entry.text, row)
            text.setObjectName("historyText")
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            text.setWordWrap(True)
            layout.addWidget(text)
            actions = QHBoxLayout()
            details = QLabel(row)
            self.history_details[entry.id] = details
            self._update_details(details, entry)
            details.setObjectName("muted")
            actions.addWidget(details, 1)
            if entry.original and entry.original != entry.text:
                raw = QPushButton('原文', row)
                raw.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                raw.setToolTip('复制纠错前的原文')
                raw.clicked.connect(lambda _checked=False, value=entry.original: self.app.post('copy_history', value))
                actions.addWidget(raw)
            copy = QPushButton("复制", row)
            copy.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            copy.clicked.connect(lambda _checked=False, value=entry.text: self.app.post("copy_history", value))
            actions.addWidget(copy)
            resend = QPushButton("重上屏", row)
            resend.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            resend.clicked.connect(lambda _checked=False, value=entry.text: self.app.post("redeliver", value))
            actions.addWidget(resend)
            layout.addLayout(actions)
            self.history_rows.insertWidget(self.history_rows.count() - 1, row)

    def delivery(self, entry_id, injected, error):
        for entry in self.entries:
            if entry.id == entry_id:
                entry.injected = injected
                entry.error = error
                if entry_id in self.history_details:
                    self._update_details(self.history_details[entry_id], entry)
                return

    def contrast_ratio(self):
        foreground = QColor("#F4F7FB")
        background = QColor(18, 21, 28, round(210 * self.config.hud.opacity))
        blended = QColor(
            round(background.red() * background.alphaF() + 255 * (1-background.alphaF())),
            round(background.green() * background.alphaF() + 255 * (1-background.alphaF())),
            round(background.blue() * background.alphaF() + 255 * (1-background.alphaF())),
        )
        luminance = lambda color: sum(
            weight * (channel/12.92 if channel <= 0.04045 else ((channel+0.055)/1.055)**2.4)
            for weight, channel in zip((0.2126,0.7152,0.0722),(color.redF(),color.greenF(),color.blueF()))
        )
        light, dark = sorted((luminance(foreground),luminance(blended)),reverse=True)
        return (light+0.05)/(dark+0.05)

    def clear_history(self):
        self.app.post("clear_history")
        self.entries.clear()
        self._render_history()

    def show_history(self):
        if self.fold:
            return
        self.history_frame.show()
        self.history_toggle.setText("收起")
        self._render_history()
        self._set_compact(self.mode == "idle")

    def hide_history(self):
        if self.config.hud.history_visible:
            return
        self.history_frame.hide()
        self.history_toggle.setText("历史")
        self._set_compact(self.mode == "idle")

    def toggle_history(self):
        if self.history_frame.isVisible():
            self.hide_history()
        else:
            self.show_history()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.config.hud.mouse_passthrough:
            self.drag_start = event.globalPosition().toPoint()
            self.drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            pointer = event.globalPosition().toPoint()
            screen = QGuiApplication.screenAt(pointer) or self.screen()
            self._move_inside_screen(screen, pointer - self.drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.drag_offset is not None:
            pointer = event.globalPosition().toPoint()
            moved = self.drag_start is None or (pointer - self.drag_start).manhattanLength() >= 4
            self.drag_offset = None
            self.drag_start = None
            if moved:
                area = (QGuiApplication.screenAt(pointer) or self.screen()).availableGeometry()
                point = self.pos() if self.fold else self.surface.mapToGlobal(QPoint())
                mode = 'ball' if self.fold else None
                if pointer.x() <= area.left() + 16 or self.x() <= area.left() + 13:
                    mode = 'left'
                    point.setX(area.left())
                elif pointer.x() >= area.right() - 16 or self.geometry().right() >= area.right() - 14:
                    mode = 'right'
                    point.setX(area.right())
                if mode in ('left', 'right'):
                    point.setY(max(area.top(), min(pointer.y() - 22, area.bottom() - 43)))
                self.preferred_position = point
                self._fold(mode)
                self.app.post('hud_position', (point.x(), point.y()))
            elif self.fold:
                self.toggle_ball()
            if self.pending_state is not None:
                state, message = self.pending_state
                self.pending_state = None
                self.set_state(state, message)
        super().mouseReleaseEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._apply_native_styles)

