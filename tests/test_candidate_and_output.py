import unittest

from patent_namer.models import PatentCandidate, RewriteResult
from patent_namer.scoring import filter_invention_candidates, score_candidate
from patent_namer.validator import format_results, validate_rewrite_result


class CandidateAndOutputTests(unittest.TestCase):
    def test_filters_to_invention_candidates_only(self):
        candidates = [
            PatentCandidate("一种传感器校准方法", "CN1", "摘要完整，方案明确。", "G01D5/00", ["G01D5/00"], "发明", "fixture"),
            PatentCandidate("一种传感器外壳", "CN2", "外观。", "G01D", ["G01D"], "外观设计", "fixture"),
            PatentCandidate("一种传感器支架", "CN3", "结构。", "G01D", ["G01D"], "实用新型", "fixture"),
        ]

        result = filter_invention_candidates(candidates)

        self.assertEqual([item.publication_no for item in result], ["CN1"])
        self.assertGreater(score_candidate(result[0], ["传感器", "校准"]), 0)

    def test_validates_and_formats_normal_and_priority_results(self):
        normal = RewriteResult(
            title="一种传感器漂移校准方法",
            classification="",
            intro="针对多源传感器长期运行中零点漂移难以及时修正的矛盾，提出基于参考信号和历史偏差联合建模的校准方案，解决漂移误差累积导致测量结果偏离现场状态的问题，产生提升连续监测稳定性的效果。",
        )
        priority = RewriteResult(
            title="一种动力电池温度均衡系统",
            classification="B60L58/26",
            intro="针对动力电池模组在快充过程中单体温差扩大并影响热安全的矛盾，提出分区温度采集与旁路均衡联动控制方案，解决局部热积聚导致均衡滞后的问题，产生提高电池组热一致性的效果。",
        )

        self.assertEqual(validate_rewrite_result("normal", normal), [])
        self.assertEqual(validate_rewrite_result("priority", priority), [])
        self.assertIn("一种动力电池温度均衡系统 B60L58/26", format_results("priority", [priority]))
        self.assertNotIn("B60L58/26", format_results("normal", [normal]))


if __name__ == "__main__":
    unittest.main()
