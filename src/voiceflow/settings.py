from dataclasses import replace
from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QSpinBox,
    QHBoxLayout, QKeySequenceEdit, QLabel, QLineEdit, QPushButton, QScrollArea,
    QTabWidget, QVBoxLayout, QWidget, QInputDialog,
)

from .config import EVENT_NAMES, PRESETS, FeedbackConfig, FeedbackEvent, SpeechProfile


class Shortcut(QKeySequenceEdit):
    def __init__(self, hook):
        super().__init__()
        self.hook = hook
        self.setMaximumSequenceLength(1)

    def focusInEvent(self, event):
        self.hook.recording = True
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.hook.recording = False


def spin(lower, upper, unit=""):
    widget = QSpinBox()
    widget.setRange(lower, upper)
    widget.setSuffix(unit)
    return widget


def choices(items):
    widget = QComboBox()
    for label, value in items:
        widget.addItem(label, value)
    return widget


def select(widget, value):
    idx = widget.findData(value)
    if idx < 0:
        widget.addItem(str(value), value)
        idx = widget.count() - 1
    widget.setCurrentIndex(idx)


class Settings(QDialog):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle("VoiceFlow 设置")
        self.resize(720, 550)
        self.setStyleSheet("""
            QDialog, QScrollArea, QWidget#page {background: #f4f7f9;}
            QTabWidget::pane {border: 1px solid #d1dde4;}
            QTabBar::tab {padding: 8px 12px;}
            QTabBar::tab:selected {color: #12605e; font-weight: bold;}
            QGroupBox {background: white; border: 1px solid #d6e0e5; border-radius: 8px;
                       margin-top: 13px; padding: 14px;}
            QGroupBox::title {subcontrol-origin: margin; left: 12px; color: #24576a;}
            QPushButton#save {background:#156963; color:white; padding:8px 18px; border-radius:5px;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        head = QLabel("VoiceFlow  /  设置")
        head.setStyleSheet("font-size:20px; font-weight:600; color:#203249;")
        layout.addWidget(head)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.widgets = {}
        self.page("语音输入", "麦克风与自动断句")
        self.add("hotkey", "监听快捷键", Shortcut(app.hotkey))
        self.add("speech_profile", "语音预设", QComboBox())
        profile_actions = QHBoxLayout()
        self.add_profile_button = QPushButton("另存为预设")
        self.update_profile_button = QPushButton("更新自定义预设")
        self.delete_profile_button = QPushButton("删除自定义预设")
        profile_actions.addWidget(self.add_profile_button)
        profile_actions.addWidget(self.update_profile_button)
        profile_actions.addWidget(self.delete_profile_button)
        self.form.addRow("管理预设", profile_actions)
        self.form.addRow(QLabel("响应优先缩短长句等待；准确率优先采用更长停顿保留上下文。识别仍按队列顺序处理。"))
        self.add_profile_button.clicked.connect(self.add_speech_profile)
        self.update_profile_button.clicked.connect(self.update_speech_profile)
        self.delete_profile_button.clicked.connect(self.delete_speech_profile)
        self.widgets["speech_profile"].currentIndexChanged.connect(self.apply_speech_profile)
        self.add("microphone", "麦克风", QComboBox())
        denoise = QCheckBox("抑制持续底噪，增强人声")
        denoise.setToolTip("适合内置麦克风的风扇声和低频噪声。保存后从下次监听起生效。")
        self.add("denoise", "麦克风降噪", denoise)
        for key, title, lower in (("silence_ms","停顿后切句",1), ("min_speech_ms","最短有效语音",1),
                                  ("max_segment_ms","最长单句",30), ("pre_roll_ms","起始预缓冲",0)):
            self.add(key, title, spin(lower, 2147483647, " ms"))
        self.add("vad_mode", "语音检测强度", spin(0, 3))
        self.page("识别与上屏", "离线模型与文本输入")
        self.add("model", "本地模型", QComboBox())
        self.add("language", "语言", choices(zip(("自动", "中文", "英文", "日语", "韩语", "粤语"),
                                                 ("auto","zh","en","ja","ko","yue"))))
        self.add("qwen_device", "推理设备", choices((("自动（优先 CUDA）", "auto"), ("仅 CPU", "cpu"))))
        self.add("threads", "推理线程", spin(1,128))
        self.add("itn","数字与标点规范化", QCheckBox())
        self.add("output_mode", "上屏方式", choices(zip(("剪贴板粘贴","Unicode 输入","游戏 WM_CHAR"),
                                                     ("paste","unicode","wm_char"))))
        self.add("restore_clipboard", "粘贴后还原剪贴板", QCheckBox())
        self.page("提示音", "音量与事件")
        self.master = spin(0,100," %")
        self.mute = QCheckBox("全部静音")
        self.form.addRow("总音量", self.master)
        self.form.addRow(self.mute)
        self.event_fields = {}
        for name, label in zip(EVENT_NAMES, ("开始监听","停止监听","断句上屏","错误","模型就绪")):
            box = QGroupBox(label)
            form = QFormLayout(box)
            enabled = QCheckBox("启用")
            kind = choices((("内置音效","preset"), ("本地 WAV","file")))
            preset = choices(zip(("轻点","上升双音","下降双音","柔和单音","低频提示"), PRESETS))
            path = QLineEdit()
            browse = QPushButton("选择 WAV…")
            browse.clicked.connect(lambda _, widget=path: self.pick_file(widget))
            file_row = QHBoxLayout()
            file_row.addWidget(path)
            file_row.addWidget(browse)
            duration = spin(1,5000," ms")
            volume = spin(0,100," %")
            listen = QPushButton("试听")
            listen.clicked.connect(lambda _, event=name: self.preview(event))
            form.addRow(enabled, listen)
            form.addRow("来源",kind)
            form.addRow("内置音效",preset)
            form.addRow("音频文件",file_row)
            form.addRow("时长",duration)
            form.addRow("音量",volume)
            if name == "sentence":
                warning = QLabel("扬声器的声音可能被麦克风收录。播放时会暂时抑制语音检测。")
                warning.setWordWrap(True)
                enabled.toggled.connect(warning.setVisible)
                form.addRow(warning)
                warning.hide()
            self.form.addRow(box)
            self.event_fields[name] = enabled, kind, preset, path, duration, volume
        defaults = QPushButton("恢复默认提示音")
        defaults.clicked.connect(lambda: self.load_feedback(FeedbackConfig()))
        self.form.addRow(defaults)
        self.page("悬浮窗","显示与位置")
        for key, title in (("enabled","显示悬浮窗"),("blur","背景模糊"),("hide_fullscreen","全屏时隐藏"),
                           ("mouse_passthrough","鼠标穿透"),("exclude_capture","屏幕捕获时隐藏"),
                           ("history_visible","保持历史展开")):
            self.add("hud."+key,title,QCheckBox())
        self.add("hud.theme","外观",choices((("深色","dark"),("浅色","light"),("跟随系统","system"))))
        self.add("hud.opacity","面板不透明度",spin(80,100," %"))
        self.add("hud.auto_hide_ms","结果收起延时",spin(500,10000," ms"))
        self.reset_position = QCheckBox("恢复到底部居中")
        self.form.addRow("位置",self.reset_position)
        self.page("常规","Windows")
        self.add("autostart","登录后启动",QCheckBox())
        self.add("notifications","显示托盘通知",QCheckBox())
        self.add("reduce_motion","减少动态效果",QCheckBox())
        self.form.addRow("配置文件", QLabel(str(app.path)))
        footer = QHBoxLayout()
        dictionary = QPushButton('个人词库')
        dictionary.clicked.connect(lambda: app.events.put(('lexicon', None)))
        footer.addWidget(dictionary)
        self.status = QLabel()
        footer.addWidget(self.status,1)
        self.save_button = QPushButton("保存并应用")
        self.save_button.setObjectName("save")
        self.save_button.clicked.connect(self.save)
        footer.addWidget(self.save_button)
        layout.addLayout(footer)

    def page(self, name, group):
        page = QWidget()
        page.setObjectName("page")
        stack = QVBoxLayout(page)
        section = QGroupBox(group)
        self.form = QFormLayout(section)
        self.form.setVerticalSpacing(10)
        stack.addWidget(section)
        stack.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, name)

    def add(self, key, title, widget):
        self.widgets[key] = widget
        self.form.addRow(title,widget)

    def pick_file(self, widget):
        path, _ = QFileDialog.getOpenFileName(self, "选择提示音", widget.text(), "PCM WAV (*.wav)")
        if path:
            widget.setText(path)

    def load_feedback(self, cfg):
        self.master.setValue(round(cfg.master_volume*100))
        self.mute.setChecked(cfg.mute_all)
        for name, event in cfg.events.items():
            enabled, kind, preset, path, duration, volume = self.event_fields[name]
            enabled.setChecked(event.enabled)
            select(kind,event.kind)
            select(preset,event.preset)
            path.setText(event.file)
            duration.setValue(event.duration_ms)
            volume.setValue(round(event.volume*100))

    def feedback(self):
        events = {}
        for name, (enabled,kind,preset,path,duration,volume) in self.event_fields.items():
            events[name] = FeedbackEvent(enabled.isChecked(),kind.currentData(),preset.currentData(),
                                         path.text(),duration.value(),volume.value()/100)
        return FeedbackConfig(self.master.value()/100,self.mute.isChecked(),events)

    def preview(self, name):
        self.app.feedback.play(name, config=self.feedback(), preview=True)

    def _refresh_speech_profiles(self, selected):
        picker = self.widgets["speech_profile"]
        blocked = picker.blockSignals(True)
        picker.clear()
        for profile in self.speech_profiles:
            picker.addItem(profile.name, profile.id)
        index = picker.findData(selected)
        if index < 0:
            index = picker.findData("balanced")
        picker.setCurrentIndex(max(index, 0))
        picker.blockSignals(blocked)
        self.update_profile_button.setEnabled(picker.currentData() not in ("fast", "balanced", "accurate"))
        self.delete_profile_button.setEnabled(self.update_profile_button.isEnabled())

    def apply_speech_profile(self, _index):
        profile_id = self.widgets["speech_profile"].currentData()
        profile = next((item for item in self.speech_profiles if item.id == profile_id), None)
        if profile is None:
            return
        for key in ("silence_ms", "pre_roll_ms", "min_speech_ms", "max_segment_ms"):
            self.widgets[key].setValue(getattr(profile, key))
        self.widgets["vad_mode"].setValue(profile.vad_mode)
        is_custom = profile.id not in ("fast", "balanced", "accurate")
        self.update_profile_button.setEnabled(is_custom)
        self.delete_profile_button.setEnabled(is_custom)

    def _current_speech_profile(self, profile_id, name):
        return SpeechProfile(
            id=profile_id,
            name=name,
            silence_ms=self.widgets["silence_ms"].value(),
            pre_roll_ms=self.widgets["pre_roll_ms"].value(),
            min_speech_ms=self.widgets["min_speech_ms"].value(),
            max_segment_ms=self.widgets["max_segment_ms"].value(),
            vad_mode=self.widgets["vad_mode"].value(),
        ).validate()

    def add_speech_profile(self):
        name, accepted = QInputDialog.getText(self, "另存为语音预设", "预设名称")
        name = name.strip()
        if not accepted:
            return
        if not name or any(profile.name.casefold() == name.casefold() for profile in self.speech_profiles):
            self.status.setText("预设名称不能为空，且不能与现有预设重复")
            return
        try:
            profile = self._current_speech_profile(uuid4().hex, name)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.speech_profiles.append(profile)
        self._refresh_speech_profiles(profile.id)
        self.status.setText("新预设将在点击“保存并应用”后保存")

    def update_speech_profile(self):
        profile_id = self.widgets["speech_profile"].currentData()
        existing = next((item for item in self.speech_profiles if item.id == profile_id), None)
        if existing is None or profile_id in ("fast", "balanced", "accurate"):
            return
        updated = self._current_speech_profile(profile_id, existing.name)
        self.speech_profiles = [updated if item.id == profile_id else item for item in self.speech_profiles]
        self.status.setText("自定义预设将在点击“保存并应用”后更新")

    def delete_speech_profile(self):
        profile_id = self.widgets["speech_profile"].currentData()
        if profile_id in ("fast", "balanced", "accurate"):
            return
        self.speech_profiles = [item for item in self.speech_profiles if item.id != profile_id]
        self._refresh_speech_profiles("balanced")
        self.apply_speech_profile(self.widgets["speech_profile"].currentIndex())
        self.status.setText("删除将在点击“保存并应用”后生效")

    def open_settings(self):
        if not self.isVisible():
            from .audio import devices
            try:
                microphones = list(devices())
            except Exception:
                microphones = []
            for key, default, options in (("model","自动选择",[(m.label,m.key) for m in self.app.catalog]),
                                          ("microphone","系统默认",[(m,m) for m in microphones])):
                widget = self.widgets[key]
                widget.clear()
                widget.addItem(default,None)
                for label,value in options:
                    widget.addItem(label,value)
            cfg = self.app.cfg
            self.speech_profiles = list(cfg.speech_profiles)
            self._refresh_speech_profiles(cfg.speech_profile)
            for key, widget in self.widgets.items():
                value = getattr(cfg.hud,key[4:]) if key.startswith("hud.") else getattr(cfg,key)
                if isinstance(widget,QCheckBox):
                    widget.setChecked(value)
                elif isinstance(widget,QSpinBox):
                    widget.setValue(round(value*100) if key == "hud.opacity" else value)
                elif isinstance(widget,QComboBox):
                    select(widget,value)
                else:
                    widget.setKeySequence(QKeySequence(value.replace("windows","Meta")))
            self.load_feedback(cfg.feedback)
            hotkey = self.widgets["hotkey"]
            hotkey.setKeySequence(QKeySequence(cfg.hotkey.replace("windows","meta")))
            self.reset_position.setChecked(False)
            self.status.clear()
        self.show()
        self.raise_()
        self.activateWindow()

    def save(self):
        values, hud = {}, {}
        for key, widget in self.widgets.items():
            if isinstance(widget,QCheckBox):
                value = widget.isChecked()
            elif isinstance(widget,QSpinBox):
                value = widget.value()/100 if key == "hud.opacity" else widget.value()
            elif isinstance(widget,QComboBox):
                value = widget.currentData()
            else:
                value = widget.keySequence().toString(QKeySequence.SequenceFormat.PortableText).lower().replace("meta","windows")
            if key.startswith("hud."):
                hud[key[4:]] = value
            else:
                values[key] = value
        if self.reset_position.isChecked():
            hud.update(x=None,y=None)
        try:
            cfg = replace(self.app.cfg, **values, speech_profiles=tuple(self.speech_profiles),
                          hud=replace(self.app.cfg.hud, **hud), feedback=self.feedback()).validate()
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.save_button.setEnabled(False)
        self.status.setText("正在应用…")
        self.app.post("apply",cfg)

    def complete(self,error):
        self.save_button.setEnabled(True)
        self.status.setText(error or "设置已保存并应用")

    def hideEvent(self,event):
        self.app.hotkey.recording = False
        super().hideEvent(event)

