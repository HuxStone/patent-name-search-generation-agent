import unittest

from patent_namer.parser import parse_request


class RequestParserTests(unittest.TestCase):
    def test_parses_priority_request_with_region_class_and_count(self):
        request = parse_request("低空无人机巡检 优审发明 浙江 B64U10/00 3件 关键词 避障 巡检")

        self.assertEqual(request.mode, "priority")
        self.assertEqual(request.count, 3)
        self.assertIn("浙江", request.regions)
        self.assertIn("B64U10/00", request.classifications)
        self.assertIn("避障", request.keywords)
        self.assertIn("巡检", request.keywords)
        self.assertIn("低空无人机巡检", request.field)

    def test_defaults_to_one_normal_invention(self):
        request = parse_request("动力电池温度均衡")

        self.assertEqual(request.mode, "normal")
        self.assertEqual(request.count, 1)
        self.assertEqual(request.field, "动力电池温度均衡")


if __name__ == "__main__":
    unittest.main()
