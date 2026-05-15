from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import os
from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@dataclass(frozen=True, slots=True)
class SimulationScenario:
    mode: str
    text: str
    object_keyword: str
    action_keyword: str
    classification: str = ""
    region: str = ""


@dataclass(slots=True)
class SimulationSummary:
    total: int
    passed: int
    failed: int
    details: list[str] = field(default_factory=list)


SCENARIOS = [
    SimulationScenario("普通发明", "低空无人机巡检图像识别与输电线路缺陷定位", "低空无人机", "巡检图像识别"),
    SimulationScenario("普通发明", "动力锂电池包多传感器热失控早期预警", "动力锂电池包", "热失控早期预警"),
    SimulationScenario("普通发明", "工业机器人面向异形工件的柔性抓取与姿态补偿", "工业机器人", "柔性抓取"),
    SimulationScenario("普通发明", "膜法水处理系统中膜污染在线监测与反洗控制", "水处理系统", "在线监测"),
    SimulationScenario("优审发明", "新能源汽车动力电池温度均衡与安全充电控制", "动力电池", "温度均衡", "B60L58/26"),
    SimulationScenario("优审发明", "基于深度学习的工业零件表面缺陷视觉检测", "工业零件", "视觉检测", "G06V20/10"),
    SimulationScenario("优审发明", "复杂曲面零件五轴数控加工误差补偿", "五轴数控加工", "误差补偿", "G05B19/404"),
    SimulationScenario("预审发明", "电商商品图像自动识别与违规内容检测", "电商商品", "自动识别", "G06V", "杭州"),
    SimulationScenario("预审发明", "工业物联网设备状态采集与边缘网关管理", "工业物联网设备", "状态采集", "H04L", "无锡"),
    SimulationScenario("预审发明", "葡萄设施栽培环境调控与病害预警", "葡萄设施栽培", "环境调控", "A01G", "温州"),
]


def run_simulations(runs: int = 10, visible: bool = False) -> SimulationSummary:
    if not visible:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QCheckBox

    from patent_namer.models import EligibilityMatch, PatentCandidate, PreexamClass, ProtectionCenter
    from patent_namer.paths import AppPaths
    from patent_namer.ui.main_window import MainWindow
    from patent_namer.workflow import WorkflowResult

    app = QApplication.instance() or QApplication([])
    details: list[str] = []
    passed = 0
    selected_scenarios = [SCENARIOS[index % len(SCENARIOS)] for index in range(runs)]

    for index, scenario in enumerate(selected_scenarios, start=1):
        with tempfile.TemporaryDirectory() as temp_dir:
            window = MainWindow(AppPaths(Path(temp_dir)))
            window.config.search_source = "cprs"
            window.config.llm_api_key = ""
            fake_workflow = _FakeWorkflow(scenario, WorkflowResult, PatentCandidate, EligibilityMatch)
            window._make_workflow = lambda fake_workflow=fake_workflow: fake_workflow
            window.preexam_center_lookup = lambda text, scenario=scenario, ProtectionCenter=ProtectionCenter: [
                ProtectionCenter(center=f"{scenario.region or '模拟'}知识产权保护中心", region=f"模拟 {scenario.region}".strip())
            ]
            window.preexam_class_lookup = lambda center, scenario=scenario, PreexamClass=PreexamClass: [
                PreexamClass(classification=scenario.classification or "G06V", class_name=scenario.action_keyword, center=center.center)
            ]
            if visible:
                window.show()
            try:
                window.mode_combo.setCurrentText(scenario.mode)
                if scenario.mode == "预审发明":
                    _paste_text(window.region_query_input, scenario.region, QTest, Qt, QApplication)
                    window._update_protection_center_options()
                    window.class_input.setCurrentText(scenario.classification)
                elif scenario.classification:
                    _paste_text(window.class_input.lineEdit(), scenario.classification, QTest, Qt, QApplication)

                _paste_text(window.text_input, scenario.text, QTest, Qt, QApplication)
                window._update_parse_preview()
                _paste_text(window.object_keyword_input, scenario.object_keyword, QTest, Qt, QApplication)
                _paste_text(window.action_keyword_input, scenario.action_keyword, QTest, Qt, QApplication)

                QTest.mouseClick(window.search_button, Qt.MouseButton.LeftButton)
                app.processEvents()
                _assert_search_result(window, scenario)

                checkbox_holder = window.candidate_table.cellWidget(0, 3)
                checkbox = checkbox_holder.findChild(QCheckBox) if checkbox_holder else None
                if checkbox is None:
                    raise AssertionError("未找到候选专利选择框")
                if not checkbox.isChecked():
                    QTest.mouseClick(checkbox, Qt.MouseButton.LeftButton)
                QTest.mouseClick(window.rewrite_button, Qt.MouseButton.LeftButton)
                app.processEvents()
                _assert_output(window, scenario)
                passed += 1
                details.append(f"{index}. PASS {scenario.mode} {scenario.object_keyword}/{scenario.action_keyword}")
            except Exception as exc:
                details.append(f"{index}. FAIL {scenario.mode} {scenario.text}: {exc}")
            finally:
                window.close()
    return SimulationSummary(total=runs, passed=passed, failed=runs - passed, details=details)


class _FakeWorkflow:
    def __init__(self, scenario, workflow_result_type, candidate_type, match_type) -> None:
        self.scenario = scenario
        self.workflow_result_type = workflow_result_type
        self.candidate_type = candidate_type
        self.match_type = match_type

    def search(self, request):
        classification = request.classifications[0] if request.classifications else "G06V20/10"
        candidates = [
            self.candidate_type(
                title=f"一种{self.scenario.object_keyword}{self.scenario.action_keyword}方法{i}",
                publication_no=f"CN{index:09d}A",
                abstract=f"针对{self.scenario.object_keyword}在{self.scenario.action_keyword}过程中识别不稳定的场景，提出数据采集与控制联动方案。",
                main_ipc=classification,
                ipcs=[classification],
                patent_type="发明",
                source="simulation",
                selectable=False,
            )
            for index, i in enumerate(range(12), start=1)
        ]
        matches = {}
        if request.mode in {"priority", "preexam"}:
            matches = {
                candidate.publication_no: [
                    self.match_type(request.mode, classification, self.scenario.action_keyword, "simulation", "模拟分类号命中")
                ]
                for candidate in candidates
            }
        return self.workflow_result_type(
            request=request,
            candidates=candidates[:10],
            matches=matches,
            status="候选待确认",
            message="模拟检索完成",
        )


def _paste_text(widget, text: str, QTest, Qt, QApplication) -> None:
    widget.setFocus()
    QTest.keyClick(widget, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QApplication.clipboard().setText(text)
    QTest.keyClick(widget, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    QTest.qWait(5)


def _assert_search_result(window, scenario: SimulationScenario) -> None:
    headers = [window.candidate_table.horizontalHeaderItem(index).text() for index in range(4)]
    if headers != ["原名称", "公开号", "分类号", "选择"]:
        raise AssertionError(f"候选表列顺序错误：{headers}")
    if window.candidate_table.rowCount() == 0:
        raise AssertionError("未显示候选专利")
    if window.candidate_table.rowCount() > 10:
        raise AssertionError(f"候选专利超过10条：{window.candidate_table.rowCount()}")
    request = window._request_from_form()
    if request.keywords != [scenario.object_keyword, scenario.action_keyword]:
        raise AssertionError(f"检索关键词错误：{request.keywords}")
    if scenario.mode in {"优审发明", "预审发明"} and request.classifications != [scenario.classification]:
        raise AssertionError(f"分类号错误：{request.classifications}")


def _assert_output(window, scenario: SimulationScenario) -> None:
    output = window.output_text.toPlainText()
    if "一种" not in output or "针对" not in output or "提出" not in output or "解决" not in output or "产生" not in output:
        raise AssertionError(f"输出格式不完整：{output}")
    if scenario.mode == "普通发明" and scenario.classification and scenario.classification in output:
        raise AssertionError("普通发明输出不应附分类号")
    if scenario.mode in {"优审发明", "预审发明"} and scenario.classification not in output:
        raise AssertionError("优审/预审输出缺少分类号")


def main() -> int:
    parser = argparse.ArgumentParser(description="模拟运行专利名称检索生成agent客户端")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--visible", action="store_true")
    args = parser.parse_args()

    summary = run_simulations(runs=args.runs, visible=args.visible)
    for detail in summary.details:
        print(detail)
    print(f"{summary.passed}/{summary.total} passed")
    return 0 if summary.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
