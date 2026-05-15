from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .preexam import PreexamCache


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(slots=True)
class AppPaths:
    root: Path = PROJECT_ROOT

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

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
        return self.data_dir / "cache" / "preexam_cache.json"

    @property
    def preexam_cache(self) -> PreexamCache:
        return PreexamCache(self.preexam_cache_path)

    @property
    def env_path(self) -> Path:
        return self.root / ".env"

    @property
    def env_file(self) -> Path:
        return self.env_path
