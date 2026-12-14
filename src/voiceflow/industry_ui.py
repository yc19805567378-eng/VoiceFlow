import logging
from datetime import datetime
from threading import Thread

from PySide6.QtCore import QObject, QTimer, Signal, Slot, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QPushButton, QStyle, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from .industry import SOURCES, download


class PackUpdater(QObject):
    started = Signal()
    finished = Signal()
    completed = Signal(str)

    def __init__(self, store, fetch=download):
        super().__init__()
        self.store = store
        self.fetch = fetch
        self.busy = False
        self.message = ''
        self.completed.connect(self.finish, Qt.QueuedConnection)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(60000)
        QTimer.singleShot(5000, self.check)

    def check(self):
        if self.store.due():
            self.start()

    def start(self):
        if self.busy or not self.store.enabled:
            return
        self.busy = True
        self.started.emit()
        Thread(target=self.run, name='industry-update', daemon=True).start()

    def run(self):
        try:
            before = self.store.packs
            errors = self.store.update(self.fetch)
            if errors:
                message = '更新失败 · ' + '，'.join(errors)
            else:
                message = '已更新' if before is not self.store.packs else '已是最新版本'
        except Exception as exc:
            logging.warning('行业词库更新异常 %s', type(exc).__name__)
            message = '更新失败，请检查网络和目录写入权限'
        try:
            self.completed.emit(message)
        except RuntimeError:
            # 下载期间应用可能已退出 Qt 事件循环。
            return

    @Slot(str)
    def finish(self, message):
        self.message = message
        self.busy = False
        self.finished.emit()


class IndustryDialog(QDialog):
    page_size = 100

    def __init__(self, editor, updater):
        super().__init__(editor)
        self.editor = editor
        self.updater = updater
        self.store = updater.store
        self.setWindowTitle('VoiceFlow · 离线行业词库')
        self.resize(750, 525)
        self.setMinimumSize(680, 400)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(11)
        header = QHBoxLayout()
        title = QLabel('搜狗细胞词库')
        title.setObjectName('title')
        header.addWidget(title)
        header.addStretch()
        self.automatic = QCheckBox('每天自动更新')
        self.automatic.setToolTip('运行期间每 24 小时检查已启用的词包，离线时保留本地版本')
        self.automatic.clicked.connect(self.configure)
        header.addWidget(self.automatic)
        header.addSpacing(12)
        self.update_button = self.button('立即更新', updater.start, QStyle.SP_BrowserReload)
        header.addWidget(self.update_button)
        layout.addLayout(header)

        sources = QHBoxLayout()
        self.checks = {}
        for name in SOURCES:
            check = QCheckBox()
            check.clicked.connect(self.configure)
            self.checks[name] = check
            sources.addWidget(check)
        sources.addStretch()
        layout.addLayout(sources)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet('color:#476379')
        layout.addWidget(self.status)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText('搜索已启用的本地术语')
        self.search.textChanged.connect(self.filter_terms)
        layout.addWidget(self.search)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(['术语', '来源'])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setColumnWidth(1, 170)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellDoubleClicked.connect(self.choose)
        layout.addWidget(self.table, 1)
        footer = QHBoxLayout()
        self.previous = self.button('', lambda: self.show_page(self.page - 1), QStyle.SP_ArrowBack)
        self.next = self.button('', lambda: self.show_page(self.page + 1), QStyle.SP_ArrowForward)
        self.previous.setToolTip('上一页')
        self.next.setToolTip('下一页')
        self.counter = QLabel()
        footer.addWidget(self.previous)
        footer.addWidget(self.counter)
        footer.addWidget(self.next)
        footer.addStretch()
        footer.addWidget(self.button('关闭', self.reject))
        self.use_button = self.button('填入正词', self.choose)
        self.use_button.setObjectName('save')
        footer.addWidget(self.use_button)
        layout.addLayout(footer)
        self.table.itemSelectionChanged.connect(self.selection_changed)
        updater.started.connect(self.refresh)
        updater.finished.connect(self.refresh)
        self.refresh()

    def button(self, text, callback, icon=None):
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.clicked.connect(callback)
        if icon is not None:
            button.setIcon(self.style().standardIcon(icon))
        return button

    def configure(self):
        enabled = {name for name, check in self.checks.items() if check.isChecked()}
        try:
            self.store.configure(self.automatic.isChecked(), enabled)
            self.updater.message = ''
        except OSError:
            self.updater.message = '保存失败，请检查目录权限'
        self.refresh()
        self.updater.check()

    def refresh(self):
        busy = self.updater.busy
        self.automatic.setChecked(self.store.automatic)
        self.automatic.setEnabled(not busy)
        self.update_button.setEnabled(not busy and bool(self.store.enabled))
        self.update_button.setText('更新中…' if busy else '立即更新')
        for name, check in self.checks.items():
            count = len(self.store.packs.get(name, ()))
            detail = f'{count:,} 条' if count else '未下载'
            check.setText(f'{name}  ·  {detail}')
            check.setChecked(name in self.store.enabled)
            check.setEnabled(not busy)
            check.setToolTip(self.store.errors.get(name, '用于本地搜索与 Qwen 术语提示'))
        message = self.updater.message
        if busy:
            message = '正在从搜狗下载，当前词库仍可使用'
        elif not self.store.enabled:
            message = '请选择要启用的词包'
        elif not message and self.store.errors:
            message = '部分词包读取失败，请重新更新'
        elif not message and not self.store.packs:
            message = '点击立即更新，下载所选词包'
        if self.store.checked and not busy:
            stamp = datetime.fromtimestamp(self.store.checked).strftime('%Y-%m-%d %H:%M')
            message = f'上次检查 {stamp}' + (f'   ·   {message}' if message else '')
        self.status.setText(message or '已加载本地词库')
        if not busy or not hasattr(self, 'matches'):
            self.filter_terms()

    def filter_terms(self):
        self.matches = list(self.store.search(self.search.text()))
        self.show_page(0)

    def show_page(self, page):
        self.page = page
        start = page * self.page_size
        rows = self.matches[start:start + self.page_size]
        self.table.clearSelection()
        self.table.setRowCount(len(rows))
        for index, (term, name) in enumerate(rows):
            self.table.setItem(index, 0, QTableWidgetItem(term))
            self.table.setItem(index, 1, QTableWidgetItem(name))
        self.table.scrollToTop()
        count = len(self.matches)
        self.counter.setText(f'{start + 1}–{start + len(rows)} / {count:,}' if count else '暂无匹配')
        self.previous.setEnabled(page > 0)
        self.next.setEnabled(start + len(rows) < count)
        self.selection_changed()

    def selection_changed(self):
        self.use_button.setEnabled(bool(self.table.selectedItems()))

    def choose(self):
        if self.table.selectedItems():
            self.editor.target.setText(self.table.item(self.table.currentRow(), 0).text())
            self.accept()
            self.editor.target.setFocus()
