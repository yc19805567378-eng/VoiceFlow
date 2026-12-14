from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QPushButton, QStyle, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from .config import save as atomic_save
from .lexicon import Lexicon, Rule


class LexiconDialog(QDialog):
    def __init__(self, app, hud):
        super().__init__()
        self.app = app
        self.hud = hud
        self.path = app.lexicon_path
        self.setWindowTitle('VoiceFlow · 个人词库')
        self.resize(820, 540)
        self.setMinimumSize(700, 440)
        self.setStyleSheet('''
            QDialog { background:#f5f8fa; }
            QLabel, QCheckBox { color:#203747; }
            QLabel#title { font-size:20px; font-weight:600; }
            QTableWidget, QLineEdit, QComboBox { background:white; color:#182e3d;
                border:1px solid #cfdbe1; border-radius:5px; padding:5px;
                selection-background-color:#ccebe5; selection-color:#103933; }
            QTableWidget { alternate-background-color:#f5f9fa; padding:0; }
            QHeaderView::section { background:#e6eef2; color:#305367;
                padding:7px; border:0; font-weight:600; }
            QPushButton { color:#223b49; background:#fff; border:1px solid #c7d5dc;
                border-radius:5px; padding:6px 11px; }
            QPushButton:hover { background:#e8f3f1; }
            QPushButton:disabled { color:#91a3ad; }
            QPushButton#save { background:#156963; color:white; padding:7px 18px; }
            QPushButton#save:hover { background:#0b564f; }
        ''')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(11)
        header = QHBoxLayout()
        title = QLabel('个人词库')
        title.setObjectName('title')
        header.addWidget(title)
        self.industry_dialog = None
        self.industry_button = self.button('行业词库', self.open_industry, QStyle.SP_DirOpenIcon)
        header.addSpacing(12)
        header.addWidget(self.industry_button)
        header.addStretch()
        self.enabled = QCheckBox('启用词库')
        self.contextual = QCheckBox('Qwen 术语提示')
        self.contextual.setToolTip('个人术语优先，从本次录音最近三句补充最多 4 个行业词，合计最多 16 个。权重 0 只用于纠错。')
        self.enabled.toggled.connect(self.contextual.setEnabled)
        header.addWidget(self.enabled)
        header.addSpacing(15)
        header.addWidget(self.contextual)
        layout.addLayout(header)

        toolbar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索错词、正词或分类')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_rows)
        toolbar.addWidget(self.search, 1)
        self.undo_button = self.button('上一版', self.restore, QStyle.SP_ArrowBack)
        self.undo_button.setToolTip('将上一次保存前的内容载入草稿')
        toolbar.addWidget(self.undo_button)
        import_button = self.button('导入', self.import_file, QStyle.SP_DialogOpenButton)
        import_button.setToolTip('UTF-8 TXT 每行一个术语，可附权重。CSV/TSV 表头为错词、正词、分类、权重、启用。也支持词库 JSON。')
        toolbar.addWidget(import_button)
        toolbar.addWidget(self.button('导出', self.export_file, QStyle.SP_DialogSaveButton))
        self.delete_button = self.button('删除', self.delete_rows, QStyle.SP_TrashIcon)
        toolbar.addWidget(self.delete_button)
        layout.addLayout(toolbar)

        form = QHBoxLayout()
        self.candidates = QComboBox()
        self.candidates.setMaximumWidth(190)
        self.candidates.setMinimumWidth(138)
        self.candidates.currentIndexChanged.connect(self.select_candidate)
        form.addWidget(self.candidates)
        self.source = QLineEdit()
        self.source.setPlaceholderText('错词（纯术语留空）')
        self.target = QLineEdit()
        self.target.setPlaceholderText('正词或术语')
        for edit in (self.source, self.target):
            edit.setMaxLength(128)
            form.addWidget(edit, 1)
        self.target.returnPressed.connect(self.add_rule)
        self.add_button = self.button('添加', self.add_rule)
        form.addWidget(self.add_button)
        layout.addLayout(form)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(['启用', '错词', '正词 / 术语', '分类', '权重'])
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setColumnWidth(0, 65)
        self.table.setColumnWidth(3, 120)
        self.table.setColumnWidth(4, 74)
        for column in (1, 2):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self.selection_changed)
        layout.addWidget(self.table, 1)

        preview = QHBoxLayout()
        self.sample = QLineEdit()
        self.sample.setPlaceholderText('输入测试句')
        self.sample.returnPressed.connect(self.preview)
        self.result = QLineEdit()
        self.result.setReadOnly(True)
        self.result.setPlaceholderText('纠错预览')
        preview.addWidget(self.sample, 1)
        preview.addWidget(self.button('试纠错', self.preview))
        preview.addWidget(self.result, 1)
        layout.addLayout(preview)
        footer = QHBoxLayout()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        footer.addWidget(self.status, 1)
        footer.addWidget(self.button('关闭', self.reject))
        self.save_button = self.button('保存并应用', self.apply)
        self.save_button.setObjectName('save')
        footer.addWidget(self.save_button)
        layout.addLayout(footer)

    def button(self, title, callback, icon=None):
        button = QPushButton(title)
        button.setAutoDefault(False)
        if icon is not None:
            button.setIcon(self.style().standardIcon(icon))
        button.clicked.connect(callback)
        return button

    def open_industry(self):
        if self.industry_dialog is None:
            from .industry_ui import IndustryDialog
            self.industry_dialog = IndustryDialog(self, self.app.pack_updater)
        self.industry_dialog.open()

    def open_book(self):
        if not self.isVisible():
            self.load(self.app.lexicon)
            self.source.clear()
            self.target.clear()
            self.sample.clear()
            self.status.setText(f'{len(self.app.lexicon.rules)} 项 · 本地词库')
        self.refresh_candidates()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def refresh_candidates(self):
        self.candidates.clear()
        lines = [item.original or item.text for item in self.hud.entries]
        items = self.app.lexicon.suggest(lines)
        self.candidates.addItem(f'高频候选（{len(items)}）')
        self.candidates.setToolTip('最近 50 条原文中至少出现 3 句的片段')
        for word, count in items:
            self.candidates.addItem(f'{word} · {count} 句', word)

    def select_candidate(self, index):
        if index > 0:
            self.source.setText(self.candidates.itemData(index))
            self.target.setFocus()
            self.target.selectAll()

    def load(self, book):
        self.search.clear()
        self.result.clear()
        self.enabled.setChecked(book.enabled)
        self.contextual.setChecked(book.contextual)
        self.contextual.setEnabled(book.enabled)
        self.undo_button.setEnabled(Lexicon.backup(self.path).is_file())
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(0)
            self.table.setRowCount(len(book.rules))
            for row, rule in enumerate(book.rules):
                self.set_row(row, rule)
        finally:
            self.table.setUpdatesEnabled(True)
        self.selection_changed()

    def set_row(self, row, rule):
        item = QTableWidgetItem()
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
        item.setCheckState(Qt.Checked if rule.enabled else Qt.Unchecked)
        self.table.setItem(row, 0, item)
        for col, value in enumerate((rule.source, rule.target, rule.category, str(rule.weight)), 1):
            self.table.setItem(row, col, QTableWidgetItem(value))

    def draft(self):
        rules = []
        for row in range(self.table.rowCount()):
            source, target, category, weight = (self.table.item(row, col).text().strip() for col in range(1, 5))
            if not weight.isdecimal() or len(weight) > 3:
                raise ValueError(f'第 {row + 1} 行的权重应为 0 至 100 的整数')
            enabled = self.table.item(row, 0).checkState() == Qt.Checked
            rules.append(Rule(source, target, category, int(weight), enabled))
        return Lexicon(rules, enabled=self.enabled.isChecked(), contextual=self.contextual.isChecked())

    def add_rule(self):
        try:
            rule = Rule(self.source.text().strip(), self.target.text().strip())
            book = self.draft()
            if len(book.rules) >= 5000:
                raise ValueError('词库最多支持 5000 项')
            if any(item.key == rule.key for item in book.rules):
                raise ValueError('词条已存在，请直接编辑表格')
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.search.clear()
        self.table.insertRow(0)
        self.set_row(0, rule)
        self.table.selectRow(0)
        self.table.scrollToTop()
        self.source.clear()
        self.target.clear()
        self.candidates.setCurrentIndex(0)
        self.status.setText('已添加到草稿')

    def selection_changed(self):
        self.delete_button.setEnabled(bool(self.table.selectedIndexes()))

    def delete_rows(self):
        for row in sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)
        self.status.setText('已从草稿移除')

    def filter_rows(self, value):
        self.table.clearSelection()
        query = value.casefold()
        for row in range(self.table.rowCount()):
            match = any(query in self.table.item(row, col).text().casefold() for col in (1, 2, 3))
            self.table.setRowHidden(row, not match)

    def preview(self):
        try:
            self.result.setText(self.draft().correct(self.sample.text()))
        except ValueError as exc:
            self.status.setText(str(exc))

    def restore(self):
        try:
            self.load(Lexicon.previous(self.path))
            self.status.setText('上一版已载入草稿，保存后生效')
        except (ValueError, OSError) as exc:
            self.status.setText(f'回退失败 · {exc}')

    def import_file(self):
        name, _ = QFileDialog.getOpenFileName(self, '导入本地词库', str(self.path.parent),
                                               '术语文件 (*.txt *.csv *.tsv *.json)')
        if not name:
            return
        try:
            before = self.table.rowCount()
            self.load(self.draft().merge(Path(name)))
            self.status.setText(f'草稿新增 {self.table.rowCount() - before} 项，保存后生效')
        except (ValueError, OSError) as exc:
            self.status.setText(f'导入失败 · {exc}')

    def export_file(self):
        name, _ = QFileDialog.getSaveFileName(self, '导出词库', str(self.path.parent / 'VoiceFlow-词库.json'),
                                               '词库文件 (*.json)')
        if not name:
            return
        try:
            path = Path(name).resolve()
            if path in (self.path.resolve(), Lexicon.backup(self.path).resolve(), self.app.path.resolve()):
                raise ValueError('请选择其他导出文件名')
            atomic_save(path, self.draft())
            self.status.setText('已导出词库')
        except (ValueError, OSError) as exc:
            self.status.setText(f'导出失败 · {exc}')

    def apply(self):
        try:
            book = self.draft()
            book.save(self.path)
        except (ValueError, OSError) as exc:
            self.status.setText(f'保存失败 · {exc}')
            return
        self.app.lexicon = book
        self.refresh_candidates()
        self.undo_button.setEnabled(Lexicon.backup(self.path).is_file())
        self.status.setText(f'已应用 · {len(book.rules)} 项')
