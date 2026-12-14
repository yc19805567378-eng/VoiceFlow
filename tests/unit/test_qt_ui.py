import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication

from voiceflow.config import Config, FeedbackConfig
from voiceflow.hud import Hud
from voiceflow.settings import Settings
from voiceflow.tray import Tray, icon_image


@pytest.fixture(scope="session")
def qt_app():
    return QApplication.instance() or QApplication([])


class FakeApp:
    def __init__(self, tmp_path):
        self.cfg = Config()
        self.path = Path(tmp_path) / "config.json"
        self.catalog = []
        self.model = None
        self.state = "待机"
        self.pending = []
        self.commands = []
        self.events = SimpleNamespace(put=lambda item: self.commands.append(item))
        self.hotkey = SimpleNamespace(recording=False)
        self.feedback = SimpleNamespace(play=lambda *args, **kwargs: None)

    def post(self, command, value=None):
        self.commands.append((command, value))


def test_denoise_opt_in_survives_settings_and_config_roundtrip(qt_app, tmp_path, monkeypatch):
    from voiceflow import audio
    from voiceflow.config import from_dict, save, read

    monkeypatch.setattr(audio, 'devices', lambda: [])
    app = FakeApp(tmp_path)
    app.cfg = from_dict({'schema_version': 2, 'audio': {}})
    settings = Settings(app)
    settings.open_settings()
    switch = settings.widgets['denoise']
    assert not switch.isChecked()
    switch.click()
    settings.save()
    saved = app.commands[-1][1]
    assert saved.to_dict()['audio']['denoise'] is True
    save(app.path, saved)
    app.cfg = read(app.path)
    settings.hide()
    switch.setChecked(False)
    settings.open_settings()
    assert switch.isChecked()
    settings.close()
    with pytest.raises(ValueError):
        from_dict({'schema_version': 2, 'audio': {'denoise': 'false'}})


def test_settings_pages_load_and_save_v2_config(qt_app, tmp_path, monkeypatch):
    from voiceflow import audio

    monkeypatch.setattr(audio, "devices", lambda: [])
    app = FakeApp(tmp_path)
    settings = Settings(app)

    assert settings.tabs.count() == 5
    settings.open_settings()
    assert settings.widgets["silence_ms"].value() == 800
    assert settings.widgets["hotkey"].keySequence() == QKeySequence("Ctrl+Shift+Space")

    settings.widgets["silence_ms"].setValue(950)
    settings.widgets["hud.enabled"].setChecked(False)
    settings.save()

    command, saved = app.commands[-1]
    assert command == "apply"
    assert saved.silence_ms == 950
    assert saved.hud.enabled is False
    assert settings.save_button.isEnabled() is False
    settings.complete(None)
    assert settings.save_button.isEnabled() is True
    settings.hide()


def test_feedback_preview_uses_current_event_config_even_when_disabled(qt_app, tmp_path):
    app = FakeApp(tmp_path)
    calls = []
    app.feedback = SimpleNamespace(play=lambda *args, **kwargs: calls.append((args, kwargs)))
    settings = Settings(app)
    settings.load_feedback(app.cfg.feedback)
    enabled, _kind, preset, _path, duration, volume = settings.event_fields["start"]
    enabled.setChecked(False)
    preset.setCurrentIndex(preset.findData("low"))
    duration.setValue(340)
    volume.setValue(60)
    settings.master.setValue(70)

    settings.preview("start")

    args, kwargs = calls[0]
    preview_config = kwargs["config"]
    assert args == ("start",)
    assert isinstance(preview_config, FeedbackConfig)
    assert preview_config.events["start"].enabled is False
    assert preview_config.events["start"].preset == "low"
    assert preview_config.events["start"].duration_ms == 340
    assert preview_config.events["start"].volume == 0.6
    assert preview_config.master_volume == 0.7
    assert kwargs["preview"] is True
    settings.hide()


def test_hud_state_history_and_window_flags(qt_app, tmp_path):
    app = FakeApp(tmp_path)
    config = replace(app.cfg, hud=replace(app.cfg.hud, x=20, y=20))
    hud = Hud(app, config)
    qt_app.processEvents()

    assert hud.windowFlags() & Qt.WindowType.Tool
    assert hud.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    image = hud.grab().toImage()
    assert image.pixelColor(0, 0).alpha() == 0
    assert image.pixelColor(image.width() // 2, 0).alpha() > 0
    hud.show_history()
    qt_app.processEvents()
    image = hud.grab().toImage()
    assert image.pixelColor(0, 0).alpha() == 0
    hud.hide_history()
    hud.drag_offset = QPoint(0, 0)
    drag_event = SimpleNamespace(
        globalPosition=lambda: QPointF(80, 80),
        buttons=lambda: Qt.MouseButton.LeftButton,
        accept=lambda: None,
    )
    hud.mouseMoveEvent(drag_event)
    qt_app.processEvents()
    assert hud.pos() == QPoint(80, 80)
    image = hud.grab().toImage()
    assert image.pixelColor(0, 0).alpha() == 0
    hud.set_state("listening")
    assert hud.pending_state == ("listening", None)
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent
    release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(), QPointF(80, 80),
                          Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    hud.mouseReleaseEvent(release)
    assert hud.state_label.text() == "正在聆听"
    hud.add_entry({
        "id": "1/1",
        "started_at": "2026-12-09T20:00:00",
        "duration_ms": 1200,
        "latency_ms": 80,
        "model_id": "sensevoice/test",
        "text": "测试识别结果",
        "injected": False,
    })
    assert len(hud.entries) == 1
    assert hud.contrast_ratio() >= 4.5
    hud.close()


def test_tray_handles_missing_models_and_builds_state_icons(qt_app, tmp_path):
    states = ("待机", "监听中", "识别中", "加载模型", "错误")

    for state in states:
        assert not icon_image(state).isNull()

    tray = Tray(FakeApp(tmp_path))
    tray.model_menu()
    assert tray.status.text() == "状态 · 待机"
    assert tray.models.actions()[0].text() == "暂无本地模型"
    tray.icon.hide()


def test_industry_offline_selection_and_background_refresh(qt_app, tmp_path):
    from threading import Event
    from PySide6.QtCore import QEventLoop, QTimer
    from voiceflow.industry import IndustryPacks
    from voiceflow.industry_ui import PackUpdater
    from voiceflow.lexicon import Lexicon
    from voiceflow.lexicon_ui import LexiconDialog

    app = FakeApp(tmp_path)
    app.lexicon_path = tmp_path / 'lexicon.json'
    app.lexicon = Lexicon()
    app.industry = IndustryPacks(tmp_path / 'industry')
    app.industry.packs = {'计算机名词': ('语音识别', '存储器')}
    gate = Event()
    requests = []

    def fetch(name):
        requests.append(name)
        gate.wait(2)
        raise TimeoutError()

    app.pack_updater = PackUpdater(app.industry, fetch)
    editor = LexiconDialog(app, SimpleNamespace(entries=[]))
    editor.open_book()
    editor.source.setText('语音识别错词')
    editor.industry_button.click()
    panel = editor.industry_dialog
    try:
        panel.search.setText('语音')
        assert panel.table.rowCount() == 1
        panel.automatic.click()
        panel.update_button.click()
        assert not panel.update_button.isEnabled()
        panel.update_button.click()
        loop = QEventLoop()
        app.pack_updater.finished.connect(loop.quit)
        QTimer.singleShot(2500, loop.quit)
        gate.set()
        loop.exec()
        assert requests == ['计算机名词', '网络流行新词']
        assert panel.update_button.isEnabled()
        assert '失败' in panel.status.text()
        assert IndustryPacks(tmp_path / 'industry').automatic
        panel.table.selectRow(0)
        panel.use_button.click()
        assert editor.target.text() == '语音识别'
        assert editor.source.text() == '语音识别错词'
        editor.add_button.click()
        editor.save_button.click()
        assert app.lexicon.correct('语音识别错词') == '语音识别'
    finally:
        gate.set()
        app.pack_updater.timer.stop()
        panel.close()
        editor.close()


def test_lexicon_review_apply_reopen_and_original(qt_app, tmp_path):
    from PySide6.QtWidgets import QPushButton
    from voiceflow.lexicon import Lexicon
    from voiceflow.lexicon_ui import LexiconDialog
    app = FakeApp(tmp_path)
    app.lexicon_path = tmp_path / 'lexicon.json'
    app.lexicon = Lexicon()
    hud = Hud(app, app.cfg)
    dialog = LexiconDialog(app, hud)
    try:
        for n in range(3):
            hud.add_entry(dict(id=str(n), started_at='', duration_ms=500, latency_ms=10,
                               model_id=None, text='酷达', injected=True))
        dialog.open_book()
        dialog.candidates.setCurrentIndex(1)
        assert dialog.source.text() == '酷达'
        dialog.target.setText('CUDA')
        dialog.add_button.click()
        assert app.lexicon.correct('酷达') == '酷达'
        dialog.save_button.click()
        assert app.lexicon.correct('酷达') == 'CUDA'
        assert Lexicon.read(app.lexicon_path).correct('酷达') == 'CUDA'
        dialog.close()
        dialog.open_book()
        assert dialog.table.rowCount() == 1
        dialog.table.selectRow(0)
        dialog.delete_button.click()
        dialog.save_button.click()
        assert app.lexicon.correct('酷达') == '酷达'
        dialog.undo_button.click()
        dialog.save_button.click()
        assert app.lexicon.correct('酷达') == 'CUDA'
        hud.add_entry(dict(id='new', started_at='', duration_ms=500, latency_ms=10,
                           model_id=None, original='酷达', text='CUDA', injected=True))
        hud.show_history()
        next(b for b in hud.findChildren(QPushButton) if b.text() == '原文').click()
        assert app.commands[-1] == ('copy_history', '酷达')
    finally:
        dialog.close()
        hud.close()


def test_tray_reports_waiting_sentences_without_text(qt_app, tmp_path):
    from voiceflow.controller import Controller
    app = Controller(tmp_path, tmp_path/'config.json', Config())
    app.working = True
    tray = Tray(app)
    try:
        app.submit(b'next')
        assert app.events.get_nowait() == ('refresh', None)
        tray.refresh()
        assert '排队 1 句' in tray.status.text()
        app.asr.get_nowait()
        app.asr.task_done()
        tray.refresh()
        assert '排队' not in tray.status.text()
    finally:
        tray.icon.hide()


def test_restart_runs_shutdown_before_relaunch(qt_app, tmp_path):
    from voiceflow.controller import Controller
    app = Controller(tmp_path, tmp_path / 'config.json', Config())
    tray = Tray(app)
    try:
        restart = next(a for a in tray.menu.actions() if a.text() == '重启软件')
        closed = []
        app.engine = SimpleNamespace(close=lambda: closed.append('engine'))
        restart.trigger()
        app.post('exit')
        app.command_loop()
        assert closed == ['engine']
        assert app.events.get_nowait() == ('quit', True)
    finally:
        tray.icon.hide()


def test_history_changes_only_on_click(qt_app, tmp_path, monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QCursor
    from PySide6.QtTest import QTest

    app = FakeApp(tmp_path)
    hud = Hud(app, app.cfg)
    try:
        hud.add_entry(dict(id='1', started_at='', duration_ms=500, latency_ms=10,
                           model_id=None, text='验证悬停', injected=True))
        button = hud.history_toggle
        qt_app.processEvents()
        monkeypatch.setattr(QCursor, 'pos', lambda: button.mapToGlobal(button.rect().center()))
        QTest.mouseMove(button, button.rect().center())
        QTest.qWait(350)
        assert hud.history_frame.isHidden() and button.text() == '历史'
        QTest.mouseClick(button, Qt.LeftButton)
        assert hud.history_frame.isVisible() and button.text() == '收起'
        monkeypatch.setattr(QCursor, 'pos', lambda: hud.message.mapToGlobal(hud.message.rect().center()))
        qt_app.sendEvent(button, QEvent(QEvent.Type.Leave))
        qt_app.sendEvent(hud, QEvent(QEvent.Type.Leave))
        QTest.qWait(450)
        assert hud.history_frame.isVisible() and button.text() == '收起'
        QTest.mouseClick(button, Qt.LeftButton)
        assert hud.history_frame.isHidden()
    finally:
        hud.close()


def test_position_save_skips_style_refresh(qt_app, tmp_path, monkeypatch):
    app = FakeApp(tmp_path)
    hud = Hud(app, app.cfg)
    try:
        qt_app.processEvents()
        calls = []
        monkeypatch.setattr(hud, '_apply_native_styles', lambda: calls.append(True))
        hud.move(40, 45)
        hud.preferred_position = hud.pos()
        hud.refresh_config(replace(app.cfg, hud=replace(app.cfg.hud, x=40, y=45)))
        assert calls == []
        assert hud.pos() == QPoint(40, 45)
    finally:
        hud.close()


def test_narrow_history_keeps_recording_bar_in_place(qt_app, tmp_path):
    from PySide6.QtWidgets import QLabel, QPushButton

    app = FakeApp(tmp_path)
    hud = Hud(app, app.cfg)
    try:
        sample = '这里是一段用来检验窄窗口历史记录排版的中文。' * 3
        hud.add_entry(dict(id='1', started_at='', duration_ms=500, latency_ms=234,
                           model_id=None, text=sample, injected=True))
        qt_app.processEvents()
        anchor = hud.surface.mapToGlobal(QPoint())
        hud.show_history()
        qt_app.processEvents()
        text = hud.findChild(QLabel, 'historyText')
        assert text.width() >= 220
        assert len([w for w in hud.findChildren(QLabel, 'historyText') if w.isVisible()]) == 1
        assert hud.surface.mapToGlobal(QPoint()) == anchor
        resend = next(b for b in hud.findChildren(QPushButton) if b.text() == '重上屏')
        assert resend.y() > text.geometry().bottom()
        resend.click()
        assert app.commands[-1] == ('redeliver', sample)
        hud.hide_history()
        qt_app.processEvents()
        assert hud.surface.mapToGlobal(QPoint()) == anchor
    finally:
        hud.close()


def test_delivery_keeps_history_actions_usable(qt_app, tmp_path):
    from PySide6.QtWidgets import QLabel, QPushButton
    app = FakeApp(tmp_path)
    hud = Hud(app, app.cfg)
    try:
        hud.add_entry(dict(id='one', started_at='', duration_ms=500, latency_ms=10,
                           model_id=None, text='第一句', injected=False))
        hud.show_history()
        qt_app.processEvents()
        copy = next(b for b in hud.findChildren(QPushButton) if b.text() == '复制')
        hud.delivery('one', True, '')
        assert copy.isVisible()
        copy.click()
        assert app.commands[-1] == ('copy_history', '第一句')
        assert any('已上屏' in label.text() for label in hud.findChildren(QLabel))
    finally:
        hud.close()


def test_ball_and_edge_restore_without_toggling_recording(qt_app, tmp_path):
    from PySide6.QtTest import QTest

    app = FakeApp(tmp_path)
    hud = Hud(app, app.cfg)
    try:
        qt_app.processEvents()
        anchor = hud.geometry()
        hud.toggle_ball()
        assert hud.width() == hud.height() == 44
        hud.set_state('listening')
        assert hud.width() == 44
        QTest.mouseClick(hud, Qt.LeftButton)
        assert hud.width() == 560
        hud.set_state('idle')
        assert hud.geometry() == anchor
        area = hud.screen().availableGeometry()
        for edge in (area.left(), area.right()):
            target = QPoint(edge, area.center().y())
            QTest.mousePress(hud, Qt.LeftButton, pos=QPoint(20, 15))
            QTest.mouseMove(hud, hud.mapFromGlobal(target))
            QTest.mouseRelease(hud, Qt.LeftButton, pos=hud.mapFromGlobal(target))
            assert hud.width() <= 12
            assert hud.geometry().contains(target)
            QTest.mouseClick(hud, Qt.LeftButton)
            assert hud.width() == 300
        assert all(command != 'toggle' for command, _ in app.commands)
    finally:
        hud.close()


def test_hud_returns_to_parked_corner(qt_app, tmp_path):
    app = FakeApp(tmp_path)
    corner = qt_app.primaryScreen().availableGeometry().bottomRight()
    hud = Hud(app, replace(app.cfg, hud=replace(app.cfg.hud, x=corner.x(), y=corner.y())))
    try:
        hud.set_state('idle')
        qt_app.processEvents()
        idle = hud.geometry()
        for state in ('listening', 'recognizing', 'result', 'idle'):
            hud.set_state(state, '连续识别文字' * 30)
            qt_app.processEvents()
            assert hud.geometry().bottomRight() == idle.bottomRight()
        assert hud.geometry() == idle
    finally:
        hud.close()
from PySide6.QtWidgets import QInputDialog


def test_speech_profiles_can_be_added_updated_deleted_and_reopened(qt_app, tmp_path, monkeypatch):
    from voiceflow import audio

    monkeypatch.setattr(audio, "devices", lambda: [])
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("会议记录", True))
    app = FakeApp(tmp_path)
    settings = Settings(app)
    settings.open_settings()

    picker = settings.widgets["speech_profile"]
    picker.setCurrentIndex(picker.findData("fast"))
    assert settings.widgets["silence_ms"].value() == 500
    assert settings.widgets["max_segment_ms"].value() == 6000
    settings.widgets["silence_ms"].setValue(620)
    settings.add_speech_profile()
    settings.save()
    app.cfg = app.commands[-1][1]
    settings.hide()
    settings.open_settings()

    picker = settings.widgets["speech_profile"]
    custom_index = picker.findData(app.cfg.speech_profile)
    assert custom_index >= 0
    assert settings.widgets["silence_ms"].value() == 620
    picker.setCurrentIndex(custom_index)
    settings.widgets["silence_ms"].setValue(700)
    settings.update_speech_profile()
    settings.save()
    app.cfg = app.commands[-1][1]
    settings.hide()
    settings.open_settings()
    assert settings.widgets["silence_ms"].value() == 700

    settings.delete_speech_profile()
    assert settings.widgets["speech_profile"].currentData() == "balanced"
    settings.save()
    app.cfg = app.commands[-1][1]
    settings.hide()
    settings.open_settings()
    assert settings.widgets["speech_profile"].findData("custom-placeholder") == -1
    assert all(profile.name != "会议记录" for profile in app.cfg.speech_profiles)
    settings.hide()
