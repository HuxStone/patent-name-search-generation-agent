import unittest

from patent_namer.models import BasisRow, PatentCandidate
from patent_namer.priority import filter_priority_matches, ipc_matches, norm_ipc


class PriorityMatchingTests(unittest.TestCase):
    def test_ipc_matching_supports_exact_and_wildcard(self):
        self.assertEqual(norm_ipc(" b60l 58/26 "), "B60L58/26")
        self.assertTrue(ipc_matches("B60L*", "B60L58/26"))
        self.assertTrue(ipc_matches("B60L58/26", "B60L58/26"))
        self.assertFalse(ipc_matches("B60K*", "B60L58/26"))

    def test_filters_matches_and_respects_exclusions(self):
        rows = [
            BasisRow(
                row_id="r1",
                system="新三样",
                file_name="basis.pdf",
                page="4",
                branch_no="1.1",
                ipcs=["B60L*"],
                excluded_ipcs=["B60L3/00"],
                keyword_phrases=["动力电池", "热管理"],
            ),
            BasisRow(
                row_id="r2",
                system="绿色技术",
                file_name="green.pdf",
                page="8",
                branch_no="2.1",
                ipcs=["C02F*"],
                excluded_ipcs=[],
                keyword_phrases=["污水"],
            ),
        ]
        candidate = PatentCandidate(
            title="一种动力电池温度均衡系统",
            publication_no="CN123",
            abstract="公开了一种动力电池热管理与温度均衡方案。",
            main_ipc="B60L58/26",
            ipcs=["B60L58/26"],
            patent_type="发明",
            source="fixture",
        )

        matches = filter_priority_matches(rows, candidate)

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].classification, "B60L58/26")
        self.assertEqual(matches[0].keyword, "动力电池")
        self.assertIn("新三样", matches[0].source)


if __name__ == "__main__":
    unittest.main()
