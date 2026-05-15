from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class AppConfig:
    search_source: str = "cprs"
    cprs_base_url: str = "https://cprs.patentstar.com.cn"
    cprs_username: str = ""
    cprs_password: str = ""
    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    default_count: int = 1
    cache_ttl_days: int = 30


class ConfigStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> AppConfig:
        values = self._read_env()
        search_source = values.get("SEARCH_SOURCE", "cprs")
        if search_source not in {"cprs", "google_patents"}:
            search_source = "cprs"
        return AppConfig(
            search_source=search_source,
            cprs_base_url=values.get("CPRS_BASE_URL", "https://cprs.patentstar.com.cn"),
            cprs_username=values.get("CPRS_USERNAME", ""),
            cprs_password=values.get("CPRS_PASSWORD", ""),
            llm_base_url=values.get("LLM_BASE_URL") or values.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            llm_api_key=values.get("LLM_API_KEY") or values.get("DEEPSEEK_API_KEY", ""),
            llm_model=values.get("LLM_MODEL") or values.get("DEEPSEEK_MODEL", "deepseek-chat"),
            default_count=max(1, min(int(values.get("DEFAULT_COUNT", "1") or "1"), 10)),
            cache_ttl_days=int(values.get("CACHE_TTL_DAYS", "30") or "30"),
        )

    def save(self, config: AppConfig) -> None:
        self.path.write_text(
            "\n".join(
                [
                    "# 本文件仅保存在本机，请勿提交或发送给他人。",
                    f"SEARCH_SOURCE={config.search_source}",
                    f"CPRS_BASE_URL={config.cprs_base_url}",
                    f"CPRS_USERNAME={config.cprs_username}",
                    f"CPRS_PASSWORD={config.cprs_password}",
                    f"LLM_BASE_URL={config.llm_base_url}",
                    f"LLM_API_KEY={config.llm_api_key}",
                    f"LLM_MODEL={config.llm_model}",
                    f"DEFAULT_COUNT={config.default_count}",
                    f"CACHE_TTL_DAYS={config.cache_ttl_days}",
                    "",
                ]
            ),
            encoding="utf-8",
        )

    def _read_env(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        values: dict[str, str] = {}
        for raw_line in self.path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
        return values
