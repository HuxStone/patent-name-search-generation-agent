from __future__ import annotations

from dataclasses import replace
from typing import Iterable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from patent_namer.cprs import CPRSClient
from patent_namer.google_patents import build_google_patents_search, format_google_patents_search
from patent_namer.llm import DeepSeekRewriter, fallback_rewrite
from patent_namer.models import EligibilityMatch, PatentCandidate, PatentRequest, PreexamClass, ProtectionCenter, RewriteResult
from patent_namer.parser import parse_request
from patent_namer.paths import AppPaths
from patent_namer.preexam import JJSIPClient, PreexamCache
from patent_namer.priority import load_basis_rows
from patent_namer.query_keywords import generate_query_keywords
from patent_namer.settings import AppConfig, ConfigStore
from patent_namer.validator import format_results
from patent_namer.workflow import PatentWorkflow


MODE_LABELS = {
    "normal": "普通发明",
    "priority": "优审发明",
    "preexam": "预审发明",
}

MODE_VALUES = {label: key for key, label in MODE_LABELS.items()}

SEARCH_SOURCE_LABELS = {
    "cprs": "CPRS",
    "google_patents": "Google Patents",
}


class SettingsDialog(QDialog):
    def __init__(self, store: ConfigStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.config = store.load()

        self.setWindowTitle("设置")
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        tabs = QTabWidget()
        root.addWidget(tabs)

        cprs_tab = QWidget()
        cprs_form = QFormLayout(cprs_tab)
        self.cprs_base_url = QLineEdit(self.config.cprs_base_url)
        self.cprs_username = QLineEdit(self.config.cprs_username)
        self.cprs_password = QLineEdit(self.config.cprs_password)
        self.cprs_password.setEchoMode(QLineEdit.EchoMode.Password)
        cprs_form.addRow("CPRS 地址", self.cprs_base_url)
        cprs_form.addRow("CPRS 账号", self.cprs_username)
        cprs_form.addRow("CPRS 密码", self.cprs_password)
        tabs.addTab(cprs_tab, "CPRS")

        llm_tab = QWidget()
        llm_form = QFormLayout(llm_tab)
        self.llm_base_url = QLineEdit(self.config.llm_base_url)
        self.llm_api_key = QLineEdit(self.config.llm_api_key)
        self.llm_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.llm_model = QLineEdit(self.config.llm_model)
        llm_form.addRow("DeepSeek Base URL", self.llm_base_url)
        llm_form.addRow("API Key", self.llm_api_key)
        llm_form.addRow("模型", self.llm_model)
        tabs.addTab(llm_tab, "大模型")

        general_tab = QWidget()
        general_form = QFormLayout(general_tab)
        self.search_source = QComboBox()
        for value, label in SEARCH_SOURCE_LABELS.items():
            self.search_source.addItem(label, value)
        source_index = self.search_source.findData(self.config.search_source)
        self.search_source.setCurrentIndex(max(source_index, 0))
        self.default_count = QSpinBox()
        self.default_count.setRange(1, 10)
        self.default_count.setValue(self.config.default_count)
        self.cache_ttl_days = QSpinBox()
        self.cache_ttl_days.setRange(1, 365)
        self.cache_ttl_days.setValue(self.config.cache_ttl_days)
        general_form.addRow("默认检索源", self.search_source)
        general_form.addRow("默认输出数量", self.default_count)
        general_form.addRow("JJSIP 缓存天数", self.cache_ttl_days)
        tabs.addTab(general_tab, "通用")

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        save = QPushButton("保存")
        cancel = QPushButton("取消")
        save.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        root.addLayout(buttons)

    def accept(self) -> None:
        config = AppConfig(
            search_source=self.search_source.currentData() or "cprs",
            cprs_base_url=self.cprs_base_url.text().strip(),
            cprs_username=self.cprs_username.text().strip(),
            cprs_password=self.cprs_password.text(),
            llm_base_url=self.llm_base_url.text().strip(),
            llm_api_key=self.llm_api_key.text().strip(),
            llm_model=self.llm_model.text().strip() or "deepseek-chat",
            default_count=self.default_count.value(),
            cache_ttl_days=self.cache_ttl_days.value(),
        )
        self.store.save(config)
        self.config = config
        super().accept()


class MainWindow(QMainWindow):
    def __init__(self, paths: AppPaths | None = None) -> None:
        super().__init__()
        self.paths = paths or AppPaths()
        self.store = ConfigStore(self.paths.env_file)
        self.config = self.store.load()
        self.preexam_center_lookup = self._query_protection_centers
        self.preexam_class_lookup = self._query_preexam_classes
        self.preexam_classes: list[PreexamClass] = []
        self.candidates: list[PatentCandidate] = []
        self.matches: dict[str, list[EligibilityMatch]] = {}
        self.rewrite_results: list[RewriteResult] = []
        self._updating_query_keywords = False
        self._query_keywords_manual = False

        self.setWindowTitle("专利名称检索生成agent")
        self.resize(1180, 760)
        self._build_ui()
        self._refresh_status("就绪", "输入技术领域或方案后开始检索。")

    def _build_ui(self) -> None:
        toolbar = QToolBar("主工具栏")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        settings_action = QAction("设置", self)
        settings_action.triggered.connect(self.open_settings)
        toolbar.addAction(settings_action)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(10)
        self.setCentralWidget(central)

        self.work_area = QWidget()
        work_layout = QHBoxLayout(self.work_area)
        work_layout.setContentsMargins(0, 0, 0, 0)
        work_layout.setSpacing(12)

        self.input_box = QWidget()
        input_layout = QVBoxLayout(self.input_box)
        input_layout.setContentsMargins(0, 0, 0, 0)
        input_layout.setSpacing(8)

        self.control_panel = QWidget()
        top_layout = QGridLayout(self.control_panel)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setHorizontalSpacing(10)
        top_layout.setVerticalSpacing(8)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["普通发明", "优审发明", "预审发明"])
        self.mode_combo.currentTextChanged.connect(self._mode_changed)
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 10)
        self.count_spin.setValue(min(self.config.default_count, 10))
        self.region_label = QLabel("地区（仅预审可用）")
        self.region_query_input = QLineEdit()
        self.region_query_input.setPlaceholderText("输入城市名")
        self.region_query_input.setMaximumWidth(150)
        self.region_query_input.textChanged.connect(self._schedule_protection_center_lookup)
        self.protection_center_combo = QComboBox()
        self.protection_center_combo.setMinimumWidth(280)
        self.protection_center_combo.setEnabled(False)
        self.protection_center_combo.currentIndexChanged.connect(self._protection_center_changed)
        region_holder = QWidget()
        region_layout = QHBoxLayout(region_holder)
        region_layout.setContentsMargins(0, 0, 0, 0)
        region_layout.setSpacing(8)
        region_layout.addWidget(self.region_query_input, 0)
        region_layout.addWidget(self.protection_center_combo, 1)
        self.class_input = self._editable_combo("限定分类号，可选，例如：G06F...")
        self.class_input.currentTextChanged.connect(self._classification_changed)
        self.keyword_input = self._editable_combo("限定关键词，可选，用逗号分隔")
        self._set_combo_options(self.class_input, [])
        self._set_combo_options(self.keyword_input, [])
        self._set_protection_center_options([])
        self.text_input = QTextEdit()
        self.text_input.setPlaceholderText("输入客户的技术领域或具体方案，例如：低空无人机巡检图像识别与缺陷定位")
        self.text_input.setMinimumHeight(150)
        self.text_input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.text_input.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.text_input.textChanged.connect(self._schedule_parse_preview)

        self.search_button = QPushButton("开始检索")
        self.rewrite_button = QPushButton("生成名称简介")
        self.copy_button = QPushButton("复制输出")
        self.optimize_keywords_button = QPushButton("模型优化关键词")
        self.search_button.clicked.connect(self.search_candidates)
        self.rewrite_button.clicked.connect(self.rewrite_selected)
        self.copy_button.clicked.connect(self.copy_output)
        self.optimize_keywords_button.clicked.connect(self.optimize_query_keywords)
        self.query_editor_bar = QWidget()
        query_editor_layout = QHBoxLayout(self.query_editor_bar)
        query_editor_layout.setContentsMargins(0, 0, 0, 0)
        query_editor_layout.setSpacing(8)
        self.object_keyword_input = QLineEdit()
        self.object_keyword_input.setPlaceholderText("用什么东西")
        self.object_keyword_input.textEdited.connect(self._mark_query_keywords_manual)
        self.action_keyword_input = QLineEdit()
        self.action_keyword_input.setPlaceholderText("干什么事情")
        self.action_keyword_input.textEdited.connect(self._mark_query_keywords_manual)
        self.query_class_input = QLineEdit()
        self.query_class_input.setReadOnly(True)
        self.query_class_input.setPlaceholderText("分类号")
        query_editor_layout.addWidget(QLabel("检索式"))
        query_editor_layout.addWidget(QLabel("用什么东西"))
        query_editor_layout.addWidget(self.object_keyword_input, 1)
        query_editor_layout.addWidget(QLabel("干什么事情"))
        query_editor_layout.addWidget(self.action_keyword_input, 1)
        query_editor_layout.addWidget(QLabel("分类号"))
        query_editor_layout.addWidget(self.query_class_input, 1)
        query_editor_layout.addWidget(self.optimize_keywords_button)
        query_editor_layout.addStretch(1)
        query_editor_layout.addWidget(self.search_button)
        self.input_action_bar = self.query_editor_bar

        top_layout.addWidget(QLabel("需求模式"), 0, 0)
        top_layout.addWidget(self.mode_combo, 0, 1)
        top_layout.addWidget(QLabel("数量"), 0, 2)
        top_layout.addWidget(self.count_spin, 0, 3)
        top_layout.addWidget(self.region_label, 0, 4)
        top_layout.addWidget(region_holder, 0, 5)
        top_layout.addWidget(QLabel("分类号"), 1, 0)
        top_layout.addWidget(self.class_input, 1, 1, 1, 3)
        top_layout.addWidget(QLabel("关键词"), 1, 4)
        top_layout.addWidget(self.keyword_input, 1, 5)
        top_layout.setColumnStretch(5, 1)
        root.addWidget(self.control_panel)
        self.input_title = QLabel("输入")
        self.input_title.setObjectName("sectionTitle")
        input_layout.addWidget(self.input_title)
        input_layout.addWidget(self.text_input, 1)
        input_layout.addWidget(self.query_editor_bar)
        work_layout.addWidget(self.input_box, 1)

        self.output_box = QWidget()
        output_layout = QVBoxLayout(self.output_box)
        output_layout.setContentsMargins(0, 0, 0, 0)
        output_layout.setSpacing(6)
        self.output_title = QLabel("输出")
        self.output_title.setObjectName("sectionTitle")
        output_layout.addWidget(self.output_title)
        self.output_text = QTextEdit()
        self.output_text.setPlaceholderText("候选确认后，这里输出可直接复制的专利名称与简介。")
        self.output_text.setMinimumHeight(150)
        self.output_text.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.output_text.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        output_layout.addWidget(self.output_text)
        output_buttons = QHBoxLayout()
        output_buttons.addStretch(1)
        output_buttons.addWidget(self.copy_button)
        output_layout.addLayout(output_buttons)
        work_layout.addWidget(self.output_box, 1)

        self.candidate_box = QWidget()
        candidate_layout = QVBoxLayout(self.candidate_box)
        candidate_layout.setContentsMargins(0, 0, 0, 0)
        candidate_layout.setSpacing(6)
        self.candidate_title = QLabel("候选专利")
        self.candidate_title.setObjectName("sectionTitle")
        candidate_layout.addWidget(self.candidate_title)
        self.candidate_table = QTableWidget(0, 4)
        self.candidate_table.setHorizontalHeaderLabels(["原名称", "公开号", "分类号", "选择"])
        self.candidate_table.verticalHeader().setVisible(False)
        self.candidate_table.setAlternatingRowColors(True)
        self.candidate_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.candidate_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.candidate_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.candidate_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.candidate_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.candidate_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.candidate_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        candidate_layout.addWidget(self.candidate_table)
        self.candidate_action_bar = QWidget()
        candidate_action_layout = QHBoxLayout(self.candidate_action_bar)
        candidate_action_layout.setContentsMargins(0, 0, 0, 0)
        candidate_action_layout.setSpacing(10)
        candidate_action_layout.addStretch(1)
        candidate_action_layout.addWidget(self.rewrite_button)
        candidate_layout.addWidget(self.candidate_action_bar)
        self.main_splitter = QSplitter(Qt.Orientation.Vertical)
        self.main_splitter.setHandleWidth(8)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.addWidget(self.work_area)
        self.main_splitter.addWidget(self.candidate_box)
        self.main_splitter.setStretchFactor(0, 2)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([460, 220])
        root.addWidget(self.main_splitter, 1)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.parse_timer = QTimer(self)
        self.parse_timer.setInterval(350)
        self.parse_timer.setSingleShot(True)
        self.parse_timer.timeout.connect(self._update_parse_preview)
        self.protection_center_timer = QTimer(self)
        self.protection_center_timer.setInterval(450)
        self.protection_center_timer.setSingleShot(True)
        self.protection_center_timer.timeout.connect(self._update_protection_center_options)

        self._apply_style()
        self._mode_changed(self.mode_combo.currentText())

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow { background: #f5f7fb; }
            QToolBar { background: #ffffff; border-bottom: 1px solid #d9dee8; spacing: 6px; }
            QLabel#sectionTitle { font-weight: 600; padding: 0 0 2px 2px; }
            QLineEdit, QTextEdit, QComboBox, QSpinBox {
                background: #ffffff;
                border: 1px solid #cfd6e4;
                border-radius: 4px;
                padding: 6px;
            }
            QPushButton {
                background: #2455a6;
                color: white;
                border: 0;
                border-radius: 4px;
                padding: 7px 14px;
            }
            QPushButton:hover { background: #1e4a92; }
            QTableWidget {
                background: #ffffff;
                border: 1px solid #d9dee8;
                gridline-color: #edf0f5;
            }
            QHeaderView::section {
                background: #eef2f8;
                padding: 6px;
                border: 0;
                border-right: 1px solid #d9dee8;
            }
            """
        )
        font = QFont("Microsoft YaHei UI", 9)
        QApplication.instance().setFont(font)

    def _mode_changed(self, label: str) -> None:
        is_preexam = MODE_VALUES.get(label, "normal") == "preexam"
        self.region_query_input.setEnabled(is_preexam)
        self.protection_center_combo.setEnabled(is_preexam)
        self._update_protection_center_options()
        self._update_parse_preview()

    def _schedule_parse_preview(self) -> None:
        if self.sender() is self.text_input:
            self._query_keywords_manual = False
        self.parse_timer.start()

    def _schedule_protection_center_lookup(self) -> None:
        if not hasattr(self, "protection_center_timer"):
            return
        self.protection_center_timer.start()

    def _mark_query_keywords_manual(self) -> None:
        if not self._updating_query_keywords:
            self._query_keywords_manual = True

    def _query_keywords_from_editor(self) -> list[str]:
        values = [
            self.object_keyword_input.text().strip(),
            self.action_keyword_input.text().strip(),
        ]
        result: list[str] = []
        for value in values:
            if value and value not in result:
                result.append(value)
        return result

    def _request_from_form(self) -> PatentRequest:
        raw = self.text_input.toPlainText().strip()
        parsed = parse_request(raw)
        mode = MODE_VALUES.get(self.mode_combo.currentText(), parsed.mode)
        regions = [item.strip() for item in self.region_query_input.text().replace(",", " ").split() if item.strip()]
        classes = [item.strip() for item in self.class_input.currentText().replace(",", " ").split() if item.strip()]
        keywords = self._query_keywords_from_editor()
        center = self.protection_center_combo.currentData()
        if mode == "preexam" and isinstance(center, ProtectionCenter) and center.region:
            for region in reversed([item for item in center.region.split() if item]):
                if region not in regions:
                    regions.insert(0, region)
        return replace(
            parsed,
            mode=mode,
            field=raw,
            count=min(self.count_spin.value(), 10),
            regions=regions or parsed.regions,
            classifications=classes,
            keywords=keywords,
            explicit_keywords=keywords,
            protection_center=center.center if mode == "preexam" and isinstance(center, ProtectionCenter) else parsed.protection_center,
        )

    def _query_protection_centers(self, query: str) -> list[ProtectionCenter]:
        cache = PreexamCache(self.paths.preexam_cache_path, ttl_days=self.config.cache_ttl_days)
        return JJSIPClient(cache=cache).query_centers(query).centers

    def _query_preexam_classes(self, center: ProtectionCenter) -> list[PreexamClass]:
        cache = PreexamCache(self.paths.preexam_cache_path, ttl_days=self.config.cache_ttl_days)
        return JJSIPClient(cache=cache).query_center_classes(center)

    def _update_protection_center_options(self) -> None:
        if not hasattr(self, "protection_center_combo"):
            return
        if MODE_VALUES.get(self.mode_combo.currentText(), "normal") != "preexam":
            self._set_protection_center_options([], placeholder="")
            return
        query = self.region_query_input.text().strip()
        if not query:
            self._set_protection_center_options([], placeholder="输入地区后查询保护中心")
            return
        try:
            centers = self.preexam_center_lookup(query)
        except Exception as exc:
            self._set_protection_center_options([], placeholder=f"保护中心查询失败：{exc}")
            return
        self._set_protection_center_options(centers)

    def _set_protection_center_options(
        self,
        centers: list[ProtectionCenter],
        placeholder: str = "未匹配保护中心",
    ) -> None:
        current = self.protection_center_combo.currentData()
        current_center = current.center if isinstance(current, ProtectionCenter) else ""
        self.protection_center_combo.blockSignals(True)
        self.protection_center_combo.clear()
        if centers:
            selected_index = 0
            for index, center in enumerate(centers):
                self.protection_center_combo.addItem(center.display, center)
                if center.center == current_center:
                    selected_index = index
            self.protection_center_combo.setCurrentIndex(selected_index)
        else:
            self.protection_center_combo.addItem(placeholder, None)
        self.protection_center_combo.blockSignals(False)
        self._protection_center_changed()

    def _protection_center_changed(self) -> None:
        center = self.protection_center_combo.currentData()
        if MODE_VALUES.get(self.mode_combo.currentText(), "normal") != "preexam" or not isinstance(center, ProtectionCenter):
            self.preexam_classes = []
            self._set_combo_options(self.class_input, [])
            self._set_combo_options(self.keyword_input, [])
            self._update_parse_preview()
            return
        try:
            self.preexam_classes = self.preexam_class_lookup(center)
        except Exception as exc:
            self.preexam_classes = []
            self._refresh_status("分类表查询失败", str(exc))
        self._set_combo_options(self.class_input, [item.classification for item in self.preexam_classes], preserve_text=False)
        self._set_combo_options(self.keyword_input, [item.class_name for item in self.preexam_classes], preserve_text=False)
        self._update_parse_preview()

    def _editable_combo(self, placeholder: str) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        combo.lineEdit().setPlaceholderText(placeholder)
        combo.currentTextChanged.connect(self._update_parse_preview)
        return combo

    def _classification_changed(self, text: str) -> None:
        classification = text.strip().upper()
        if hasattr(self, "query_class_input"):
            self.query_class_input.setText(classification)
        if not classification:
            return
        for item in self.preexam_classes:
            if item.classification.upper() == classification:
                self.keyword_input.setCurrentText(item.class_name)
                return

    def _set_combo_options(self, combo: QComboBox, values: list[str], preserve_text: bool = True) -> None:
        current_text = combo.currentText().strip() if preserve_text else ""
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("")
        for value in values:
            if value:
                combo.addItem(value)
        combo.setCurrentText(current_text)
        combo.blockSignals(False)
        completer = QCompleter(values, self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        combo.setCompleter(completer)

    def _update_parse_preview(self) -> None:
        if not hasattr(self, "object_keyword_input"):
            return
        self.query_class_input.setText(self.class_input.currentText().strip())
        if self._query_keywords_manual:
            return
        keywords = generate_query_keywords(self.text_input.toPlainText())
        self._updating_query_keywords = True
        try:
            self.object_keyword_input.setText(keywords.object_keyword)
            self.action_keyword_input.setText(keywords.action_keyword)
        finally:
            self._updating_query_keywords = False

    def optimize_query_keywords(self) -> None:
        text = self.text_input.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "提示", "请先输入技术领域或技术方案。")
            return
        if not self.config.llm_api_key:
            keywords = generate_query_keywords(text)
            self._refresh_status("已生成本地关键词", "未配置 DeepSeek API Key，已使用本地规则。")
        else:
            try:
                rewriter = DeepSeekRewriter(
                    base_url=self.config.llm_base_url,
                    api_key=self.config.llm_api_key,
                    model=self.config.llm_model,
                )
                keywords = rewriter.suggest_query_keywords(text)
                self._refresh_status("关键词已优化", "已根据输入文本更新检索关键词。")
            except Exception as exc:
                keywords = generate_query_keywords(text)
                self._refresh_status("模型优化失败", f"{exc}；已使用本地规则。")
        self._updating_query_keywords = True
        try:
            self.object_keyword_input.setText(keywords.object_keyword)
            self.action_keyword_input.setText(keywords.action_keyword)
        finally:
            self._updating_query_keywords = False
        self._query_keywords_manual = True

    def _refresh_status(self, state: str, detail: str = "") -> None:
        message = f"{state}：{detail}" if detail else state
        self.status_bar.showMessage(message)

    def open_settings(self) -> None:
        dialog = self.open_settings_dialog()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.config = dialog.config
            self.count_spin.setValue(self.config.default_count)
            self._refresh_status("设置已保存", "CPRS 与 DeepSeek 配置已写入本机 .env。")

    def open_settings_dialog(self) -> SettingsDialog:
        return SettingsDialog(self.store, self)

    def _make_workflow(self) -> PatentWorkflow:
        basis_rows = load_basis_rows(self.paths.basis_rows_path)
        cache = PreexamCache(self.paths.preexam_cache_path)
        return PatentWorkflow(
            cprs=CPRSClient(
                base_url=self.config.cprs_base_url,
                username=self.config.cprs_username,
                password=self.config.cprs_password,
            ),
            basis_rows=basis_rows,
            jjsip=JJSIPClient(cache=cache),
            paths=self.paths,
        )

    def _validate_search_request(self, request: PatentRequest, show_message: bool = True) -> bool:
        message = ""
        if not request.field:
            message = "请先输入技术领域或技术方案。"
        elif not request.keywords:
            message = "请先确认或填写检索式关键词。"
        elif request.mode == "priority" and not request.classifications:
            message = "优审模式请先填写分类号。"
        elif request.mode == "preexam" and not request.classifications:
            message = "预审模式请先选择保护中心分类号。"
        if not message:
            return True
        if show_message:
            QMessageBox.information(self, "提示", message)
            self._refresh_status("无法检索", message)
        return False

    def search_candidates(self) -> None:
        self._update_parse_preview()
        request = self._request_from_form()
        if not self._validate_search_request(request):
            return
        if self.config.search_source == "google_patents":
            search = build_google_patents_search(request)
            self.candidates = []
            self.matches = {}
            self._fill_candidates([])
            self.output_text.setPlainText(format_google_patents_search(search))
            self._refresh_status("已生成 Google Patents 检索式", "可复制链接到浏览器检索。")
            return
        self._refresh_status("正在检索", "正在按关键词与模式筛选发明专利。")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = self._make_workflow().search(request)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            self._refresh_status("检索失败", str(exc))
            QMessageBox.warning(self, "检索失败", str(exc))
            return
        QApplication.restoreOverrideCursor()
        self.candidates = result.candidates
        self.matches = result.matches
        self._fill_candidates(result.candidates)
        self._refresh_status("检索完成", f"候选 {len(result.candidates)} 件。{result.message}")

    def _fill_candidates(self, candidates: Iterable[PatentCandidate]) -> None:
        rows = list(candidates)[:10]
        self.candidate_table.setRowCount(len(rows))
        for row, candidate in enumerate(rows):
            values = [candidate.title, candidate.publication_no, candidate.classification]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() ^ Qt.ItemFlag.ItemIsEditable)
                self.candidate_table.setItem(row, col, item)
            checkbox = QCheckBox()
            checkbox.setChecked(candidate.selectable)
            holder = QWidget()
            layout = QHBoxLayout(holder)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(checkbox)
            self.candidate_table.setCellWidget(row, 3, holder)

    def _selected_candidates(self) -> list[PatentCandidate]:
        selected: list[PatentCandidate] = []
        for row, candidate in enumerate(self.candidates[: self.candidate_table.rowCount()]):
            widget = self.candidate_table.cellWidget(row, 3)
            checkbox = widget.findChild(QCheckBox) if widget else None
            if checkbox and checkbox.isChecked():
                selected.append(candidate)
        return selected

    def rewrite_selected(self) -> None:
        request = self._request_from_form()
        selected = self._selected_candidates()
        if not selected:
            QMessageBox.information(self, "提示", "请先勾选至少一件候选专利。")
            return
        self._refresh_status("正在生成", "正在按指定格式改写名称与简介。")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if self.config.llm_api_key:
                rewriter = DeepSeekRewriter(
                    base_url=self.config.llm_base_url,
                    api_key=self.config.llm_api_key,
                    model=self.config.llm_model,
                )
                results = []
                for candidate in selected[: request.count]:
                    classification = self._classification_for_rewrite(request, candidate)
                    results.append(rewriter.rewrite(request.mode, candidate, classification))
            else:
                results = [
                    fallback_rewrite(
                        request.mode,
                        candidate,
                        self._classification_for_rewrite(request, candidate),
                    )
                    for candidate in selected[: request.count]
                ]
            self.rewrite_results = results
            self.output_text.setPlainText(format_results(request.mode, results))
        except Exception as exc:
            self._refresh_status("生成失败", str(exc))
            QMessageBox.warning(self, "生成失败", str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()
        self._refresh_status("生成完成", f"已生成 {len(self.rewrite_results)} 件。")

    def _classification_for_rewrite(self, request: PatentRequest, candidate: PatentCandidate) -> str:
        if request.mode not in {"priority", "preexam"}:
            return ""
        if request.classifications:
            return request.classifications[0]
        match_list = self.matches.get(candidate.publication_no) or []
        if match_list:
            return match_list[0].classification
        return candidate.main_ipc

    def copy_output(self) -> None:
        text = self.output_text.toPlainText()
        if not text.strip():
            return
        QApplication.clipboard().setText(text)
        self._refresh_status("已复制", "输出内容已复制到剪贴板。")


def run() -> int:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    return app.exec()
