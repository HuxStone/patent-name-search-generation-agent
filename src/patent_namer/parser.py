from __future__ import annotations

import re

from .models import PatentRequest


TASK_ALIASES = {
    "priority": ("优审发明", "优审", "优先审查"),
    "preexam": ("预审发明", "预审", "保护中心"),
    "normal": ("普通发明", "普通", "常规发明"),
}

TASK_LABELS = {
    "normal": "普通发明",
    "priority": "优审发明",
    "preexam": "预审发明",
}

REGION_TERMS = [
    "内蒙古自治区",
    "新疆维吾尔自治区",
    "广西壮族自治区",
    "宁夏回族自治区",
    "西藏自治区",
    "黑龙江",
    "北京",
    "天津",
    "上海",
    "重庆",
    "河北",
    "山西",
    "辽宁",
    "吉林",
    "江苏",
    "浙江",
    "安徽",
    "福建",
    "江西",
    "山东",
    "河南",
    "湖北",
    "湖南",
    "广东",
    "海南",
    "四川",
    "贵州",
    "云南",
    "陕西",
    "甘肃",
    "青海",
    "内蒙古",
    "新疆",
    "广西",
    "宁夏",
    "西藏",
    "杭州",
    "苏州",
    "南京",
    "广州",
    "深圳",
    "武汉",
    "成都",
    "西安",
    "青岛",
    "济南",
]

CLASS_RE = re.compile(r"\b([A-HY]\d{2}[A-Z](?:\s*\d+/\d+)?)\b", re.I)
COUNT_RE = re.compile(r"(\d+)\s*(?:件|条|个|项)")
SPLIT_RE = re.compile(r"[\s,，;；、/|｜:：。.!！?？（）()《》<>\"'“”‘’\[\]【】]+")


def parse_request(raw_text: str) -> PatentRequest:
    text = (raw_text or "").strip()
    mode = _detect_mode(text)
    count = _extract_count(text)
    classifications = _dedupe(_normalize_class(match.group(1)) for match in CLASS_RE.finditer(text))
    regions = _dedupe(region for region in sorted(REGION_TERMS, key=len, reverse=True) if region in text)
    explicit_keywords = _extract_keyword_tail(text)
    field = _clean_field(text, classifications)
    keywords = _dedupe([*explicit_keywords, *[item for item in SPLIT_RE.split(field) if len(item) >= 2]])
    center_match = re.search(r"([\u4e00-\u9fff]{1,20}(?:知识产权)?保护中心)", text)
    return PatentRequest(
        mode=mode,
        raw_text=text,
        field=field or text,
        count=count,
        regions=regions,
        classifications=classifications,
        keywords=keywords,
        explicit_keywords=explicit_keywords,
        protection_center=center_match.group(1) if center_match else "",
    )


def _detect_mode(text: str) -> str:
    for mode, aliases in TASK_ALIASES.items():
        if any(alias in text for alias in aliases):
            return mode
    return "normal"


def _extract_count(text: str) -> int:
    match = COUNT_RE.search(text)
    if not match:
        return 1
    return max(1, min(int(match.group(1)), 10))


def _extract_keyword_tail(text: str) -> list[str]:
    if "关键词" not in text:
        return []
    tail = text.split("关键词", 1)[1].strip(" ：:，,。")
    return [part for part in SPLIT_RE.split(tail) if len(part) >= 2]


def _clean_field(text: str, classifications: list[str]) -> str:
    cleaned = text
    if "关键词" in cleaned:
        cleaned = cleaned.split("关键词", 1)[0]
    for aliases in TASK_ALIASES.values():
        for alias in aliases:
            cleaned = cleaned.replace(alias, " ")
    for region in REGION_TERMS:
        cleaned = cleaned.replace(region, " ")
    for cls in classifications:
        cleaned = cleaned.replace(cls, " ")
        cleaned = cleaned.replace(cls.replace(" ", ""), " ")
    cleaned = COUNT_RE.sub(" ", cleaned)
    cleaned = re.sub(r"[\u4e00-\u9fff]{1,20}(?:知识产权)?保护中心", " ", cleaned)
    cleaned = re.sub(r"(请|帮我|给我|检索|输出|生成|需要|符合|的|专利|名称|简介)", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" ，,。;；")


def _normalize_class(value: str) -> str:
    return re.sub(r"\s+", "", value.upper()).strip("，,、；;。()（）")


def _dedupe(values) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        item = str(value or "").strip()
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result
