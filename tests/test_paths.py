from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from patent_namer.paths import AppPaths


class AppPathsTests(unittest.TestCase):
    def test_frozen_app_reads_bundled_data_and_writes_next_to_exe(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            exe_dir = temp / "dist"
            bundle_root = temp / "bundle"
            exe_dir.mkdir()
            bundled_cache = bundle_root / "data" / "cache" / "preexam_cache.json"
            bundled_cache.parent.mkdir(parents=True)
            bundled_cache.write_text('{"city_index|all": {"cities": []}}', encoding="utf-8")
            bundled_priority = bundle_root / "data" / "priority"
            bundled_priority.mkdir(parents=True)

            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(bundle_root), create=True),
                patch.object(sys, "executable", str(exe_dir / "专利名称检索生成agent.exe")),
            ):
                paths = AppPaths()

                expected_root = exe_dir.resolve()
                expected_bundle = bundle_root.resolve()

                self.assertEqual(paths.root, expected_root)
                self.assertEqual(paths.data_dir, expected_bundle / "data")
                self.assertEqual(paths.env_path, expected_root / ".env")
                self.assertEqual(paths.preexam_cache_path, expected_root / "data" / "cache" / "preexam_cache.json")
                self.assertEqual(
                    paths.preexam_cache_path.read_text(encoding="utf-8"),
                    bundled_cache.read_text(encoding="utf-8"),
                )

    def test_frozen_app_prefers_external_priority_data_when_present(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            exe_dir = temp / "dist"
            bundle_root = temp / "bundle"
            (exe_dir / "data" / "priority").mkdir(parents=True)
            (bundle_root / "data" / "priority").mkdir(parents=True)

            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(bundle_root), create=True),
                patch.object(sys, "executable", str(exe_dir / "专利名称检索生成agent.exe")),
            ):
                paths = AppPaths()

                self.assertEqual(paths.data_dir, exe_dir.resolve() / "data")


if __name__ == "__main__":
    unittest.main()
