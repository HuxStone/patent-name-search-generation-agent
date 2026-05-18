from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .preexam import PreexamCache


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _default_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return PROJECT_ROOT


def _default_bundle_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS).resolve()
    return PROJECT_ROOT


@dataclass(slots=True)
class AppPaths:
    root: Path = field(default_factory=_default_root)
    bundle_root: Path = field(default_factory=_default_bundle_root)

    @property
    def data_dir(self) -> Path:
        external_data = self.root / "data"
        if not getattr(sys, "frozen", False) or (external_data / "priority").exists():
            return external_data
        bundled_data = self.bundle_root / "data"
        if bundled_data.exists():
            return bundled_data
        return external_data

    @property
    def priority_dir(self) -> Path:
        return self.data_dir / "priority"

    @property
    def basis_rows_path(self) -> Path:
        return self.priority_dir / "basis_rows.xlsx"

    @property
    def basis_index_path(self) -> Path:
        return self.priority_dir / ".basis_index.json"

    @property
    def agency_rules_path(self) -> Path:
        return self.priority_dir / "agency_rules.json"

    @property
    def preexam_cache_path(self) -> Path:
        target = self.root / "data" / "cache" / "preexam_cache.json"
        self._seed_preexam_cache(target)
        return target

    @property
    def preexam_cache(self) -> PreexamCache:
        return PreexamCache(self.preexam_cache_path)

    @property
    def env_path(self) -> Path:
        return self.root / ".env"

    @property
    def env_file(self) -> Path:
        return self.env_path

    def _seed_preexam_cache(self, target: Path) -> None:
        if target.exists():
            return
        source = self.bundle_root / "data" / "cache" / "preexam_cache.json"
        if not source.exists() or source == target:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
