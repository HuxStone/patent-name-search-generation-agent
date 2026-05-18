import unittest

from patent_namer.models import BasisRow, PatentCandidate, PatentRequest, PreexamItem, PreexamResult
from patent_namer.workflow import PatentWorkflow


class FakeCPRS:
    username = "user"
    password = "password"

    def __init__(self, candidates):
        self.candidates = candidates
        self.logged_in = False
        self.last_query = ""

    def login(self):
        self.logged_in = True

    def search(self, query, row_count=20):
        self.last_query = query
        return self.candidates


class FakeJJSIP:
    def query_ipc(self, **kwargs):
        return PreexamResult(
            query_key="G06V",
            raw_html="",
            items=[PreexamItem(center="浙江省知识产权保护中心", classification="G06V", text="图像识别")],
        )


def sample_candidates():
    return [
        PatentCandidate(
            title="一种无人机巡检图像缺陷识别方法",
            publication_no="CN1",
            abstract="针对无人机巡检图像中缺陷边界弱且背景干扰复杂的场景。",
            main_ipc="H04N5/00",
            ipcs=["H04N5/00", "G06V20/10"],
            patent_type="发明",
            source="fixture",
        ),
        PatentCandidate(
            title="一种无人机巡检支架",
            publication_no="CN2",
            abstract="支架结构。",
            main_ipc="B64U20/00",
            ipcs=["B64U20/00"],
            patent_type="实用新型",
            source="fixture",
        ),
    ]


class SimulatedWorkflowTests(unittest.TestCase):
    def test_normal_search_simulation_keeps_inventions_only(self):
        cprs = FakeCPRS(sample_candidates())
        workflow = PatentWorkflow(cprs=cprs, basis_rows=[], jjsip=FakeJJSIP())

        result = workflow.search(
            PatentRequest(
                mode="normal",
                raw_text="",
                field="无人机巡检图像缺陷识别",
                keywords=["无人机", "巡检", "图像", "缺陷"],
            )
        )

        self.assertEqual(result.status, "候选待确认")
        self.assertEqual([item.publication_no for item in result.candidates], ["CN1"])
        self.assertIn("无人机", cprs.last_query)
        self.assertNotIn("缺陷识别", cprs.last_query)

    def test_search_limits_candidates_to_ten(self):
        many = [
            PatentCandidate(
                title=f"一种图像识别方法{i}",
                publication_no=f"CN{i}",
                abstract="针对图像识别场景中的缺陷边界弱问题提出方案。",
                main_ipc="G06V20/10",
                ipcs=["G06V20/10"],
                patent_type="发明",
                source="fixture",
            )
            for i in range(12)
        ]
        workflow = PatentWorkflow(cprs=FakeCPRS(many), basis_rows=[], jjsip=FakeJJSIP())

        result = workflow.search(
            PatentRequest(
                mode="normal",
                raw_text="",
                field="图像识别缺陷检测",
                keywords=["图像识别", "缺陷检测"],
            )
        )

        self.assertEqual(len(result.candidates), 10)

    def test_priority_search_simulation_uses_basis_class_and_keyword(self):
        workflow = PatentWorkflow(
            cprs=FakeCPRS(sample_candidates()),
            basis_rows=[
                BasisRow(
                    row_id="1",
                    system="优审",
                    file_name="fixture",
                    page="1",
                    branch_no="1",
                    ipcs=["G06V*"],
                    keyword_phrases=["巡检图像"],
                )
            ],
            jjsip=FakeJJSIP(),
        )

        result = workflow.search(
            PatentRequest(
                mode="priority",
                raw_text="",
                field="无人机巡检图像缺陷识别",
                keywords=["无人机", "巡检图像"],
            )
        )

        self.assertEqual([item.publication_no for item in result.candidates], ["CN1"])
        self.assertEqual(result.matches["CN1"][0].classification, "G06V20/10")

    def test_preexam_search_simulation_uses_jjsip_class_scope(self):
        workflow = PatentWorkflow(cprs=FakeCPRS(sample_candidates()), basis_rows=[], jjsip=FakeJJSIP())

        result = workflow.search(
            PatentRequest(
                mode="preexam",
                raw_text="",
                field="无人机巡检图像缺陷识别",
                regions=["浙江", "杭州"],
                classifications=["G06V"],
                keywords=["无人机", "巡检图像"],
            )
        )

        self.assertEqual([item.publication_no for item in result.candidates], ["CN1"])
        self.assertEqual(result.matches["CN1"][0].classification, "G06V")


if __name__ == "__main__":
    unittest.main()
