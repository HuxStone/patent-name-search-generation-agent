import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import QComboBox, QGroupBox, QToolBar

from patent_namer.models import EligibilityMatch, PatentCandidate, PreexamClass, ProtectionCenter
from patent_namer.paths import AppPaths
from tests.scenario_fixtures import builtin_scenarios
from patent_namer.ui.main_window import MainWindow


class UISmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_main_window_can_be_created(self):
        window = MainWindow()
        self.assertIn("专利名称检索生成agent", window.windowTitle())
        self.assertEqual(window.mode_combo.currentText(), "普通发明")

    def test_main_window_does_not_show_scenario_entry(self):
        window = MainWindow()

        toolbar_texts = [action.text() for toolbar in window.findChildren(QToolBar) for action in toolbar.actions()]

        self.assertNotIn("场景", toolbar_texts)
        self.assertNotIn("检索", toolbar_texts)
        self.assertNotIn("生成", toolbar_texts)

    def test_builtin_scenarios_can_simulate_visible_form_fields(self):
        window = MainWindow()

        for scenario in builtin_scenarios():
            with self.subTest(scenario=scenario.title):
                window.config.search_source = scenario.search_source
                window.mode_combo.setCurrentText({"normal": "普通发明", "priority": "优审发明", "preexam": "预审发明"}[scenario.mode])
                window.count_spin.setValue(scenario.count)
                window.region_query_input.setText(scenario.region_query)
                window.class_input.setCurrentText("，".join(scenario.classifications))
                window.keyword_input.setCurrentText("，".join(scenario.keywords))
                window.text_input.setPlainText(scenario.field)

                self.assertEqual(window.text_input.toPlainText(), scenario.field)
                self.assertEqual(window.count_spin.value(), scenario.count)
                self.assertEqual(window.text_input.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
                self.assertEqual(window.output_text.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
                if scenario.classifications:
                    self.assertEqual(window.class_input.currentText(), "，".join(scenario.classifications))
                if scenario.keywords:
                    self.assertEqual(window.keyword_input.currentText(), "，".join(scenario.keywords))

    def test_main_window_does_not_show_status_panel(self):
        window = MainWindow()

        group_titles = [group.title() for group in window.findChildren(QGroupBox)]

        self.assertNotIn("状态", group_titles)

    def test_main_layout_does_not_use_nested_white_group_boxes(self):
        window = MainWindow()

        group_titles = [group.title() for group in window.findChildren(QGroupBox)]

        self.assertEqual(group_titles, [])
        self.assertEqual(window.candidate_title.text(), "候选专利")
        self.assertEqual(window.output_title.text(), "输出")
        self.assertEqual(window.copy_button.parentWidget(), window.output_box)
        self.assertEqual(window.output_text.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOn)

    def test_candidate_table_is_scrollable_and_uses_compact_columns(self):
        window = MainWindow()
        candidate = PatentCandidate(
            title="一种无人机巡检方法",
            publication_no="CN123456789A",
            abstract="摘要",
            main_ipc="G06V20/10",
            ipcs=["G06V20/10"],
            patent_type="发明",
            source="fixture",
        )

        window.candidates = [candidate]
        window._fill_candidates([candidate])
        headers = [
            window.candidate_table.horizontalHeaderItem(index).text()
            for index in range(window.candidate_table.columnCount())
        ]

        self.assertEqual(headers, ["选择", "原名称", "公开号", "分类号"])
        self.assertEqual(window.candidate_table.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.assertEqual(window._selected_candidates(), [candidate])

    def test_input_area_is_scrollable_and_action_buttons_are_left_aligned(self):
        window = MainWindow()

        self.assertEqual(window.text_input.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.assertEqual(window.search_button.parentWidget(), window.input_action_bar)
        self.assertEqual(window.rewrite_button.parentWidget(), window.candidate_action_bar)

    def test_settings_dialog_has_default_search_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            window = MainWindow(AppPaths(Path(temp_dir)))
            dialog = window.open_settings_dialog()

            self.assertEqual(dialog.search_source.currentData(), "cprs")
            self.assertIn("Google Patents", [dialog.search_source.itemText(i) for i in range(dialog.search_source.count())])

    def test_google_patents_source_generates_search_expression(self):
        window = MainWindow()
        window.config.search_source = "google_patents"
        window.mode_combo.setCurrentText("预审发明")
        window.text_input.setPlainText("低空无人机巡检图像识别与缺陷定位")
        window.class_input.setCurrentText("G06V20/10")
        window.keyword_input.setCurrentText("低空无人机，巡检图像")

        window.search_candidates()

        output = window.output_text.toPlainText()
        self.assertIn("Google Patents 检索式", output)
        self.assertIn("patents.google.com", output)
        self.assertEqual(window.candidate_table.rowCount(), 0)

    def test_priority_rewrite_uses_matched_classification(self):
        window = MainWindow()
        window.config.llm_api_key = ""
        window.mode_combo.setCurrentText("优审发明")
        candidate = PatentCandidate(
            title="一种图像缺陷识别方法",
            publication_no="CN123456789A",
            abstract="针对巡检图像中细小缺陷边缘弱且背景纹理干扰明显的场景。",
            main_ipc="H04N5/00",
            ipcs=["H04N5/00", "G06V20/10"],
            patent_type="发明",
            source="fixture",
        )
        window.candidates = [candidate]
        window.matches = {
            candidate.publication_no: [
                EligibilityMatch("priority", "G06V20/10", "缺陷识别", "fixture", "分类号命中 G06V20/10")
            ]
        }
        window._fill_candidates([candidate])

        window.rewrite_selected()

        output = window.output_text.toPlainText()
        self.assertIn("G06V20/10", output)
        self.assertNotIn("H04N5/00", output)

    def test_region_controls_are_only_enabled_for_preexam_mode(self):
        window = MainWindow()

        self.assertFalse(window.region_query_input.isEnabled())
        self.assertFalse(window.protection_center_combo.isEnabled())

        window.mode_combo.setCurrentText("预审发明")

        self.assertTrue(window.region_query_input.isEnabled())
        self.assertTrue(window.protection_center_combo.isEnabled())

    def test_region_input_updates_protection_center_combo_and_request(self):
        window = MainWindow()
        window.preexam_center_lookup = lambda text: [
            ProtectionCenter(
                center="杭州知识产权保护中心",
                region="浙江 杭州",
                detail_url="/index.php/news/biaoge/id/266.html",
                text="杭州知识产权保护中心",
            )
        ]
        window.preexam_class_lookup = lambda center: [
            PreexamClass(classification="G06F", class_name="电数字数据处理", center=center.center),
            PreexamClass(classification="G06Q", class_name="商业的数据处理系统或方法", center=center.center),
        ]

        window.mode_combo.setCurrentText("预审发明")
        window.region_query_input.setText("杭州")
        window._update_protection_center_options()
        request = window._request_from_form()

        self.assertEqual(window.protection_center_combo.currentData().center, "杭州知识产权保护中心")
        self.assertEqual(request.regions, ["浙江", "杭州"])
        self.assertEqual(request.protection_center, "杭州知识产权保护中心")
        self.assertIsInstance(window.class_input, QComboBox)
        self.assertIsInstance(window.keyword_input, QComboBox)
        self.assertTrue(window.class_input.isEditable())
        self.assertTrue(window.keyword_input.isEditable())
        self.assertEqual(window.class_input.count(), 3)
        self.assertEqual(window.keyword_input.count(), 3)
        self.assertEqual(window.class_input.itemText(1), "G06F")
        self.assertEqual(window.keyword_input.itemText(1), "电数字数据处理")

        window.class_input.setCurrentText("G06F")
        window.keyword_input.setCurrentText("电数字数据处理")
        request = window._request_from_form()

        self.assertEqual(request.classifications, ["G06F"])
        self.assertEqual(request.explicit_keywords, ["电数字数据处理"])

    def test_switching_protection_center_replaces_classification_options(self):
        window = MainWindow()
        centers = [
            ProtectionCenter(center="中心A", region="江苏 徐州", detail_url="/a.html"),
            ProtectionCenter(center="中心B", region="江苏 徐州", detail_url="/b.html"),
        ]
        window.preexam_center_lookup = lambda text: centers

        def class_lookup(center):
            if center.center == "中心A":
                return [PreexamClass(classification="A01G", class_name="园艺", center=center.center)]
            return [PreexamClass(classification="G06F", class_name="电数字数据处理", center=center.center)]

        window.preexam_class_lookup = class_lookup
        window.mode_combo.setCurrentText("预审发明")
        window.region_query_input.setText("徐州")
        window._update_protection_center_options()
        window.class_input.setCurrentText("A01G")

        window.protection_center_combo.setCurrentIndex(1)

        self.assertEqual(window.class_input.itemText(1), "G06F")
        self.assertEqual(window.keyword_input.itemText(1), "电数字数据处理")
        self.assertEqual(window.class_input.currentText(), "")

    def test_selecting_classification_fills_matching_class_name(self):
        window = MainWindow()
        window.preexam_center_lookup = lambda text: [
            ProtectionCenter(center="中心A", region="江苏 徐州", detail_url="/a.html")
        ]
        window.preexam_class_lookup = lambda center: [
            PreexamClass(classification="A01G", class_name="园艺", center=center.center),
            PreexamClass(classification="G06F", class_name="电数字数据处理", center=center.center),
        ]

        window.mode_combo.setCurrentText("预审发明")
        window.region_query_input.setText("徐州")
        window._update_protection_center_options()
        window.class_input.setCurrentText("G06F")

        self.assertEqual(window.keyword_input.currentText(), "电数字数据处理")


if __name__ == "__main__":
    unittest.main()
