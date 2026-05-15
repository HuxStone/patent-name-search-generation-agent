from __future__ import annotations

import re

from .models import RewriteResult


CLASS_RE = re.compile(r"\b[A-HY]\d{2}[A-Z]\d*/\d+\b", re.I)
VALID_SUFFIXES = ("方法及系统", "装置", "系统", "方法", "工艺", "器", "机")
REQUIRED_INTRO_TOKENS = ("针对", "提出", "解决", "产生")


def validate_rewrite_result(mode: str, result: RewriteResult) -> list[str]:
    errors: list[str] = []
    title = (result.title or "").strip()
    if not title.startswith("一种"):
        errors.append("名称必须以“一种”开头。")
    if not any(title.endswith(suffix) for suffix in VALID_SUFFIXES):
        errors.append("名称必须以装置、器、机、系统、方法、工艺或方法及系统结尾。")
    if mode == "normal" and result.classification:
        errors.append("普通发明不应附分类号。")
    if mode in {"priority", "preexam"} and not result.classification:
        errors.append("优审/预审发明必须附分类号。")
    for token in REQUIRED_INTRO_TOKENS:
        if token not in result.intro:
            errors.append(f"简介缺少“{token}”。")
    return errors


def format_results(mode: str, results: list[RewriteResult]) -> str:
    blocks: list[str] = []
    for result in results:
        title = result.title.strip()
        if mode in {"priority", "preexam"}:
            first_line = f"{title} {result.classification.strip()}".strip()
        else:
            first_line = title
        blocks.append(f"{first_line}\n{result.intro.strip()}")
    return "\n\n".join(blocks).strip()
