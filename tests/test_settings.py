from pathlib import Path
import tempfile
import unittest

from patent_namer.settings import AppConfig, ConfigStore


class SettingsTests(unittest.TestCase):
    def test_default_search_source_loads_and_saves(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            store = ConfigStore(env_path)

            self.assertEqual(store.load().search_source, "cprs")

            store.save(AppConfig(search_source="google_patents"))

            self.assertEqual(store.load().search_source, "google_patents")
            self.assertIn("SEARCH_SOURCE=google_patents", env_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
