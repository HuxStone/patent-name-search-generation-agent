import tempfile
import unittest
import json
from pathlib import Path

from patent_namer.models import ProtectionCenter
from patent_namer.preexam import JJSIPClient, PreexamCache, parse_preexam_classes


class FakeTransport:
    def __init__(self):
        self.calls = []

    def get(self, url, params=None, timeout=20):
        self.calls.append(("GET", url, params))
        if url.endswith("/index/cid/104.html"):
            return "<option value='11'>浙江</option><option value='12'>江苏</option>"
        if url.endswith("/ajax_city.html"):
            if params == {"id": "11"}:
                return "<option value='101'>杭州</option><option value='102'>宁波</option>"
            if params == {"id": "12"}:
                return "<option value='201'>苏州</option>"
            return ""
        if url.endswith("/ajax_area.html"):
            return "<option value='22'>西湖区</option>"
        if url.endswith("/index.php/news/biaoge/id/266.html"):
            return """
            <table>
              <tr><th>序号</th><th>分类号</th><th>类名</th></tr>
              <tr><td>1</td><td>G06F</td><td>电数字数据处理</td></tr>
              <tr><td>2</td><td>G06Q</td><td>专门适用于行政、商业的数据处理系统或方法</td></tr>
            </table>
            """
        return ""

    def post(self, url, data=None, timeout=20):
        self.calls.append(("POST", url, data))
        if (data or {}).get("kwd"):
            return "<li>杭州知识产权保护中心：G06F16/00；G06Q10/00</li>"
        city = (data or {}).get("s_city")
        if city == "101":
            return '<li><h3>杭州知识产权保护中心</h3><a href="/index.php/news/biaoge/id/266.html">查看详情</a></li>'
        if city == "201":
            return "<li><h3>苏州市知识产权保护中心</h3></li>"
        return "<li><h3>浙江省知识产权保护中心</h3></li>"


class PreexamCacheTests(unittest.TestCase):
    def test_queries_jjsip_and_caches_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = PreexamCache(Path(tmp) / "preexam_cache.json")
            client = JJSIPClient(transport=FakeTransport(), cache=cache)

            first = client.query_ipc(kwd="G06F16/00", province="浙江", city="杭州", county="西湖区")
            second = client.query_ipc(kwd="G06F16/00", province="浙江", city="杭州", county="西湖区")

            self.assertIn("杭州知识产权保护中心", first.raw_html)
            self.assertEqual(first.items[0].classification, "G06F16/00")
            self.assertEqual(first.raw_html, second.raw_html)
            self.assertEqual(len(client.transport.calls), 1)

    def test_queries_protection_centers_by_region_and_caches_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = PreexamCache(Path(tmp) / "preexam_cache.json")
            client = JJSIPClient(transport=FakeTransport(), cache=cache)

            first = client.query_centers("浙江")
            second = client.query_centers("浙江")

            self.assertEqual(first.centers[0].center, "浙江省知识产权保护中心")
            self.assertEqual(first.centers[0].region, "浙江")
            self.assertEqual(second.centers[0].center, "浙江省知识产权保护中心")

    def test_queries_protection_centers_by_city_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = PreexamCache(Path(tmp) / "preexam_cache.json")
            client = JJSIPClient(transport=FakeTransport(), cache=cache)

            result = client.query_centers("杭州")
            city_get_count = sum(1 for call in client.transport.calls if call[0] == "GET" and call[1].endswith("/ajax_city.html"))
            client.query_centers("苏州")
            city_get_count_after_second_city = sum(1 for call in client.transport.calls if call[0] == "GET" and call[1].endswith("/ajax_city.html"))

            self.assertEqual(result.centers[0].center, "杭州知识产权保护中心")
            self.assertEqual(result.centers[0].region, "浙江 杭州")
            self.assertIn(("POST", "http://www.jjsip.com/index.php/news/ajax_ipc.html", {"kwd": "", "s_province": "11", "s_city": "101", "s_county": ""}), client.transport.calls)
            self.assertNotIn(("POST", "http://www.jjsip.com/index.php/news/ajax_ipc.html", {"kwd": "", "s_province": "12", "s_city": "", "s_county": ""}), client.transport.calls)
            self.assertEqual(city_get_count, city_get_count_after_second_city)

    def test_empty_center_cache_is_refreshed(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "preexam_cache.json"
            cache_path.write_text(
                json.dumps(
                    {
                        "centers|杭州": {
                            "raw_html": "<li><h3>旧空结果</h3></li>",
                            "centers": [],
                            "cached_at": "2026-05-15T00:00:00+00:00",
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            client = JJSIPClient(transport=FakeTransport(), cache=PreexamCache(cache_path))

            result = client.query_centers("杭州")

            self.assertEqual(result.centers[0].center, "杭州知识产权保护中心")
            self.assertTrue(client.transport.calls)

    def test_center_cache_without_detail_urls_is_refreshed(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "preexam_cache.json"
            cache_path.write_text(
                json.dumps(
                    {
                        "centers|杭州": {
                            "raw_html": "<li><h3>杭州知识产权保护中心</h3></li>",
                            "centers": [
                                {
                                    "center": "杭州知识产权保护中心",
                                    "region": "浙江 杭州",
                                    "detail_url": "",
                                    "text": "杭州知识产权保护中心",
                                }
                            ],
                            "cached_at": "2026-05-15T00:00:00+00:00",
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            client = JJSIPClient(transport=FakeTransport(), cache=PreexamCache(cache_path))

            result = client.query_centers("杭州")

            self.assertEqual(result.centers[0].detail_url, "/index.php/news/biaoge/id/266.html")
            self.assertTrue(client.transport.calls)

    def test_parses_center_classification_table(self):
        html = """
        <tr><th>序号</th><th>分类号</th><th>类名</th></tr>
        <tr><td>1</td><td>A01G</td><td>园艺；蔬菜、花卉的栽培</td></tr>
        <tr><td>2</td><td>G06F</td><td>电数字数据处理</td></tr>
        """

        classes = parse_preexam_classes(html, center="浙江省知识产权保护中心")

        self.assertEqual(classes[0].classification, "A01G")
        self.assertEqual(classes[0].class_name, "园艺；蔬菜、花卉的栽培")
        self.assertEqual(classes[1].center, "浙江省知识产权保护中心")

    def test_parses_center_table_with_hidden_type_columns(self):
        html = """
        <tr><th>序号</th><th>类型1</th><th>类型2</th><th>分类号</th><th>类名</th></tr>
        <tr><td>1</td><td>0</td><td>--></td><td>A01G</td><td>园艺；蔬菜、花卉的栽培</td></tr>
        """

        classes = parse_preexam_classes(html, center="浙江省知识产权保护中心")

        self.assertEqual(classes[0].classification, "A01G")
        self.assertEqual(classes[0].class_name, "园艺；蔬菜、花卉的栽培")

    def test_queries_center_classes_and_caches_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = PreexamCache(Path(tmp) / "preexam_cache.json")
            client = JJSIPClient(transport=FakeTransport(), cache=cache)
            center = ProtectionCenter(
                center="杭州知识产权保护中心",
                region="浙江 杭州",
                detail_url="/index.php/news/biaoge/id/266.html",
            )

            first = client.query_center_classes(center)
            second = client.query_center_classes(center)

            self.assertEqual(first[0].classification, "G06F")
            self.assertEqual(first[0].class_name, "电数字数据处理")
            self.assertEqual(second[1].classification, "G06Q")
            detail_gets = [call for call in client.transport.calls if call[1].endswith("/index.php/news/biaoge/id/266.html")]
            self.assertEqual(len(detail_gets), 1)


if __name__ == "__main__":
    unittest.main()
