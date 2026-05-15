import unittest

from patent_namer.google_patents import build_google_patents_search
from patent_namer.models import PatentRequest


class GooglePatentsTests(unittest.TestCase):
    def test_builds_google_patents_expression_and_url(self):
        request = PatentRequest(
            mode="preexam",
            raw_text="",
            field="低空无人机巡检图像识别与缺陷定位",
            count=3,
            classifications=["G06V20/10"],
            keywords=["低空无人机", "巡检图像", "缺陷定位"],
        )

        search = build_google_patents_search(request)

        self.assertIn('"低空无人机"', search.query)
        self.assertIn('"巡检图像"', search.query)
        self.assertIn("CPC=G06V20/low", search.query)
        self.assertIn("country:CN", search.query)
        self.assertTrue(search.url.startswith("https://patents.google.com/?q="))


if __name__ == "__main__":
    unittest.main()
