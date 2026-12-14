from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

COLORS = {"待机":"#345474","监听中":"#167564","识别中":"#24649B","加载模型":"#906721","错误":"#A74738"}


def icon_image(state):
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(COLORS[state]))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, 60, 60, 16, 16)
    pen = QPen(Qt.GlobalColor.white, 5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    for i, half in enumerate((5, 11, 17, 10, 5)):
        painter.drawLine(14 + 9*i, 32-half, 14 + 9*i, 32+half)
    painter.end()
    return QIcon(pix)


class Tray:
    def __init__(self, app):
        self.app = app
        self.images = {state: icon_image(state) for state in COLORS}
        self.icon = QSystemTrayIcon(self.images["待机"])
        self.menu = QMenu()
        self.status = self.menu.addAction("待机")
        self.status.setEnabled(False)
        self.action("设置", "settings")
        self.action('个人词库', 'lexicon')
        self.action("切换悬浮球 / 录音栏\tCtrl+Alt+H", "toggle_ball")
        self.models = self.menu.addMenu("切换模型")
        self.models.aboutToShow.connect(self.model_menu)
        self.reload = self.menu.addAction('重新加载当前模型', lambda: app.post('reload'))
        self.menu.addAction("重新扫描模型", lambda: app.post("rescan"))
        self.action("打开 models 文件夹", "folder")
        self.action("打开配置文件", "config")
        self.action("查看日志", "logs")
        self.copy = self.menu.addAction("复制待上屏文本", lambda: app.post("copy"))
        self.menu.addSeparator()
        self.menu.addAction('重启软件', lambda: app.post('restart'))
        self.menu.addAction("退出", lambda: app.post("exit"))
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self.activated)
        self.refresh()
        self.icon.show()

    def action(self, title, command):
        self.menu.addAction(title, lambda: self.app.events.put((command, None)))

    def activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.app.events.put(("settings", None))

    def model_menu(self):
        self.models.clear()
        for model in self.app.catalog:
            action = self.models.addAction(model.label)
            action.setCheckable(True)
            action.setChecked(model == self.app.model)
            action.triggered.connect(lambda _, key=model.key: self.app.post("model", key))
        if not self.app.catalog:
            self.models.addAction("暂无本地模型").setEnabled(False)

    def refresh(self):
        state = self.app.state
        self.reload.setEnabled(state != '加载模型')
        self.icon.setIcon(self.images[state])
        device = getattr(getattr(self.app, "engine", None), "status", "")
        if device:
            state += " · " + device
        waiting = getattr(self.app, 'waiting_sentences', 0)
        if waiting:
            state += f' · 排队 {waiting} 句'
        self.status.setText("状态 · " + state)
        self.icon.setToolTip("VoiceFlow · " + state)
        self.copy.setVisible(bool(self.app.pending))

