from __future__ import annotations

import json

import requests

from .models import PatentCandidate, RewriteResult
from .query_keywords import QueryKeywords, generate_query_keywords


class DeepSeekRewriter:
    def __init__(self, base_url: str, api_key: str, model: str = "deepseek-chat") -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def rewrite(self, mode: str, candidate: PatentCandidate, classification: str = "") -> RewriteResult:
        if not self.api_key:
            return fallback_rewrite(mode, candidate, classification)
        payload = {
            "model": self.model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "mode": mode,
                            "title": candidate.title,
                            "abstract": candidate.abstract,
                            "classification": classification,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
        }
        response = requests.post(
            f"{self.base_url}/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            timeout=90,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"].strip()
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        if not lines:
            return fallback_rewrite(mode, candidate, classification)
        first = lines[0]
        title = first
        if classification and first.endswith(classification):
            title = first[: -len(classification)].strip()
        intro = lines[1] if len(lines) > 1 else ""
        return RewriteResult(title=title, classification=classification, intro=intro)

    def suggest_query_keywords(self, text: str) -> QueryKeywords:
        if not self.api_key:
            return generate_query_keywords(text)
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "system",
                    "content": "从技术方案中提取两个中文检索关键词，只输出JSON：{\"object\":\"用什么东西\",\"action\":\"干什么事情\"}。",
                },
                {"role": "user", "content": text},
            ],
        }
        response = requests.post(
            f"{self.base_url}/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            timeout=60,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"].strip()
        try:
            data = json.loads(content.strip("` \n").removeprefix("json").strip())
            return QueryKeywords(str(data.get("object") or "").strip(), str(data.get("action") or "").strip())
        except Exception:
            return generate_query_keywords(text)


def fallback_rewrite(mode: str, candidate: PatentCandidate, classification: str = "") -> RewriteResult:
    title = _normalize_title(candidate.title)
    intro = (
        f"针对{_problem_from(candidate)}的矛盾，提出围绕{_solution_from(candidate)}的技术方案，"
        f"解决{_problem_from(candidate)}的问题，产生提升相关场景运行稳定性和可实施性的效果。"
    )
    return RewriteResult(title=title, classification=classification if mode in {"priority", "preexam"} else "", intro=intro)


def _normalize_title(title: str) -> str:
    title = title.strip()
    if not title.startswith("一种"):
        title = "一种" + title
    if not title.endswith(("方法及系统", "装置", "系统", "方法", "工艺", "器", "机")):
        title += "方法"
    return title


def _problem_from(candidate: PatentCandidate) -> str:
    abstract = candidate.abstract.strip("。")
    return abstract[:36] if abstract else f"{candidate.title}应用中技术特征难以稳定实现"


def _solution_from(candidate: PatentCandidate) -> str:
    title = candidate.title.replace("一种", "")
    return title[:28] or "核心结构与控制流程"


SYSTEM_PROMPT = """你是专利名称和简介改写助手。只输出两行：第一行名称，第二行简介。名称以“一种”开头；简介必须包含“针对、提出、解决、产生”。"""
