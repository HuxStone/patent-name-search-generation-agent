import unittest

from patent_namer.query_keywords import QueryKeywords, generate_query_keywords
from patent_namer.workflow import build_search_query
from patent_namer.models import PatentRequest


class QueryKeywordTests(unittest.TestCase):
    def test_generates_object_and_action_keywords(self):
        cases = [
            ("低空无人机巡检图像识别与输电线路缺陷定位", "低空无人机", "巡检图像识别"),
            ("动力锂电池包多传感器热失控早期预警", "动力锂电池包", "热失控早期预警"),
            ("工业物联网设备状态采集与边缘网关管理", "工业物联网设备", "状态采集"),
            ("葡萄设施栽培环境调控与病害预警", "葡萄设施栽培", "环境调控"),
        ]

        for text, expected_object, expected_action in cases:
            with self.subTest(text=text):
                result = generate_query_keywords(text)
                self.assertEqual(result.object_keyword, expected_object)
                self.assertEqual(result.action_keyword, expected_action)

    def test_build_search_query_uses_only_keywords_and_classification(self):
        request = PatentRequest(
            mode="priority",
            raw_text="低空无人机巡检图像识别与输电线路缺陷定位",
            field="低空无人机巡检图像识别与输电线路缺陷定位",
            classifications=["G06V20/10"],
            keywords=["低空无人机", "巡检图像识别"],
        )

        query = build_search_query(request)

        self.assertIn("G06V20/10", query)
        self.assertIn("低空无人机", query)
        self.assertIn("巡检图像识别", query)
        self.assertNotIn("输电线路缺陷定位", query)

    def test_query_keywords_can_be_constructed_from_manual_values(self):
        result = QueryKeywords("工业机器人", "柔性抓取")

        self.assertEqual(result.as_list(), ["工业机器人", "柔性抓取"])


if __name__ == "__main__":
    unittest.main()
