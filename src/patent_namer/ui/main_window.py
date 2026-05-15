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
        self.default_count.setRange(1, 20)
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

        top = QWidget()
        top_layout = QGridLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setHorizontalSpacing(10)
        top_layout.setVerticalSpacing(8)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["普通发明", "优审发明", "预审发明"])
        self.mode_combo.currentTextChanged.connect(self._mode_changed)
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 20)
        self.count_spin.setValue(self.config.default_count)
        self.region_query_input = QLineEdit()
        self.region_query_input.setPlaceholderText("地区/保护中心关键词，例如：浙江、杭州、浙江省知识产权保护中心")
        self.region_query_input.textChanged.connect(self._schedule_protection_center_lookup)
        self.protection_center_combo = QComboBox()
        self.protection_center_combo.setMinimumWidth(280)
        self.protection_center_combo.setEnabled(False)
        self.protection_center_combo.currentIndexChanged.connect(self._protection_center_changed)
        region_holder = QWidget()
        region_layout = QHBoxLayout(region_holder)
        region_layout.setContentsMargins(0, 0, 0, 0)
        region_layout.setSpacing(8)
        region_layout.addWidget(self.region_query_input, 1)
        region_layout.addWidget(self.protection_center_combo, 1)
        self.class_input = self._editable_combo("限定分类号，可选，例如：G06F...")
        self.class_input.currentTextChanged.connect(self._classification_changed)
        self.keyword_input = self._editable_combo("限定关键词，可选，用逗号分隔")
        self._set_combo_options(self.class_input, [])
        self._set_combo_options(self.keyword_input, [])
        self._set_protection_center_options([])
        self.text_input = QTextEdit()
        self.text_input.setPlaceholderText("输入客户的技术领域或具体方案，例如：低空无人机巡检图像识别与缺陷定位")
        self.text_input.setMinimumHeight(88)
        self.text_input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.text_input.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.text_input.textChanged.connect(self._schedule_parse_preview)

        self.search_button = QPushButton("开始检索")
        self.rewrite_button = QPushButton("生成名称简介")
        self.copy_button = QPushButton("复制输出")
        self.search_button.clicked.connect(self.search_candidates)
        self.rewrite_button.clicked.connect(self.rewrite_selected)
        self.copy_button.clicked.connect(self.copy_output)
        self.input_action_bar = QWidget()
        input_action_layout = QHBoxLayout(self.input_action_bar)
        input_action_layout.setContentsMargins(0, 0, 0, 0)
        input_action_layout.setSpacing(10)
        input_action_layout.addWidget(self.search_button)
        input_action_layout.addStretch(1)

        top_layout.addWidget(QLabel("需求模式"), 0, 0)
        top_layout.addWidget(self.mode_combo, 0, 1)
        top_layout.addWidget(QLabel("数量"), 0, 2)
        top_layout.addWidget(self.count_spin, 0, 3)
        top_layout.addWidget(QLabel("地区"), 0, 4)
        top_layout.addWidget(region_holder, 0, 5)
        top_layout.addWidget(QLabel("分类号"), 1, 0)
        top_layout.addWidget(self.class_input, 1, 1, 1, 3)
        top_layout.addWidget(QLabel("关键词"), 1, 4)
        top_layout.addWidget(self.keyword_input, 1, 5)
        top_layout.addWidget(self.text_input, 2, 0, 1, 6)
        top_layout.addWidget(self.input_action_bar, 3, 0, 1, 6)
        top_layout.setColumnStretch(5, 1)
        root.addWidget(top)

        candidate_box = QWidget()
        candidate_layout = QVBoxLayout(candidate_box)
        candidate_layout.setContentsMargins(0, 0, 0, 0)
        candidate_layout.setSpacing(6)
        self.candidate_title = QLabel("候选专利")
        self.candidate_title.setObjectName("sectionTitle")
        candidate_layout.addWidget(self.candidate_title)
        self.candidate_table = QTableWidget(0, 4)
        self.candidate_table.setHorizontalHeaderLabels(["选择", "原名称", "公开号", "分类号"])
        self.candidate_table.verticalHeader().setVisible(False)
        self.candidate_table.setAlternatingRowColors(True)
        self.candidate_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.candidate_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.candidate_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.candidate_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.candidate_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.candidate_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.candidate_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        candidate_layout.addWidget(self.candidate_table)
        self.candidate_action_bar = QWidget()
        candidate_action_layout = QHBoxLayout(self.candidate_action_bar)
        candidate_action_layout.setContentsMargins(0, 0, 0, 0)
        candidate_action_layout.setSpacing(10)
        candidate_action_layout.addWidget(self.rewrite_button)
        candidate_action_layout.addStretch(1)
        candidate_layout.addWidget(self.candidate_action_bar)
        root.addWidget(candidate_box, 1)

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
        root.addWidget(self.output_box)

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
        self.parse_timer.start()

    def _schedule_protection_center_lookup(self) -> None:
        if not hasattr(self, "protection_center_timer"):
            return
        self.protection_center_timer.start()

    def _request_from_form(self) -> PatentRequest:
        raw = self.text_input.toPlainText().strip()
        parsed = parse_request(raw)
        mode = MODE_VALUES.get(self.mode_combo.currentText(), parsed.mode)
        regions = [item.strip() for item in self.region_query_input.text().replace(",", " ").split() if item.strip()]
        classes = [item.strip() for item in self.class_input.currentText().replace(",", " ").split() if item.strip()]
        keywords = [item.strip() for item in self.keyword_input.currentText().replace(",", " ").split() if item.strip()]
        center = self.protection_center_combo.currentData()
        if mode == "preexam" and isinstance(center, ProtectionCenter) and center.region:
            for region in reversed([item for item in center.region.split() if item]):
                if region not in regions:
                    regions.insert(0, region)
        return replace(
            parsed,
            mode=mode,
            count=self.count_spin.value(),
            regions=regions or parsed.regions,
            classifications=classes or parsed.classifications,
            explicit_keywords=keywords or parsed.explicit_keywords,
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
            self._set_protection_center_options([], placeholder="仅预审模式可用")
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
        return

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

    def search_candidates(self) -> None:
        request = self._request_from_form()
        if not request.field:
            QMessageBox.information(self, "提示", "请先输入技术领域或技术方案。")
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
        rows = list(candidates)
        self.candidate_table.setRowCount(len(rows))
        for row, candidate in enumerate(rows):
            checkbox = QCheckBox()
            checkbox.setChecked(candidate.selectable)
            holder = QWidget()
            layout = QHBoxLayout(holder)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(checkbox)
            self.candidate_table.setCellWidget(row, 0, holder)
            values = [candidate.title, candidate.publication_no, candidate.classification]
            for col, value in enumerate(values, start=1):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() ^ Qt.ItemFlag.ItemIsEditable)
                self.candidate_table.setItem(row, col, item)

    def _selected_candidates(self) -> list[PatentCandidate]:
        selected: list[PatentCandidate] = []
        for row, candidate in enumerate(self.candidates):
            widget = self.candidate_table.cellWidget(row, 0)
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
        match_list = self.matches.get(candidate.publication_no) or []
        if match_list:
            return match_list[0].classification
        if request.classifications:
            return request.classifications[0]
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
