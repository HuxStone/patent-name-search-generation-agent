from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from .models import BasisRow, EligibilityMatch, PatentCandidate


XLSX_NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def norm_ipc(value: str) -> str:
    return (value or "").upper().replace(" ", "").replace("＊", "*").replace("／", "/").strip("，,、；;。()（）")


def ipc_matches(pattern: str, query: str) -> bool:
    pattern = norm_ipc(pattern)
    query = norm_ipc(query)
    if not pattern or not query:
        return False
    if pattern == query:
        return True
    if pattern.endswith("*"):
        return query.startswith(pattern[:-1])
    return False


def filter_priority_matches(rows: list[BasisRow], candidate: PatentCandidate) -> list[EligibilityMatch]:
    patent_text = f"{candidate.title} {candidate.abstract}"
    candidate_ipcs = [candidate.main_ipc, *candidate.ipcs]
    matches: list[EligibilityMatch] = []
    for row in rows:
        matched_ipc = _matched_ipc(row, candidate_ipcs)
        if not matched_ipc:
            continue
        keyword = _matched_keyword(row.keyword_phrases, patent_text)
        if row.keyword_phrases and not keyword:
            continue
        matches.append(
            EligibilityMatch(
                kind="priority",
                classification=matched_ipc,
                keyword=keyword,
                source=f"{row.system} | {row.file_name} p.{row.page}",
                reason=f"分类号命中 {matched_ipc}" + (f"，关键词命中 {keyword}" if keyword else ""),
            )
        )
    return matches


def load_basis_rows(path: Path) -> list[BasisRow]:
    if not path.exists():
        return []
    if path.suffix.lower() == ".json":
        return _load_basis_rows_json(path)
    return _load_basis_rows_xlsx(path)


def _matched_ipc(row: BasisRow, candidate_ipcs: list[str]) -> str:
    for query in candidate_ipcs:
        normalized_query = norm_ipc(query)
        if not normalized_query:
            continue
        if any(ipc_matches(excluded, normalized_query) for excluded in row.excluded_ipcs):
            continue
        for pattern in row.ipcs:
            if ipc_matches(pattern, normalized_query):
                return normalized_query
    return ""


def _matched_keyword(keywords: list[str], text: str) -> str:
    compact = re.sub(r"\s+", "", text or "")
    for keyword in keywords:
        clean_keyword = re.sub(r"\s+", "", keyword or "")
        if clean_keyword and clean_keyword in compact:
            return keyword
    return ""


def _split_lines(value: str) -> list[str]:
    return [line.strip() for line in str(value or "").splitlines() if line.strip()]


def _shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    return ["".join(t.text or "" for t in item.findall(".//x:t", XLSX_NS)) for item in root.findall("x:si", XLSX_NS)]


def _cell_text(cell: ET.Element, shared: list[str]) -> str:
    if cell.attrib.get("t") == "inlineStr":
        return "".join(t.text or "" for t in cell.findall(".//x:t", XLSX_NS))
    value = cell.find("x:v", XLSX_NS)
    if value is None:
        return ""
    if cell.attrib.get("t") == "s":
        return shared[int(value.text or 0)]
    return value.text or ""


def _col_index(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha())
    index = 0
    for ch in letters:
        index = index * 26 + ord(ch.upper()) - 64
    return max(0, index - 1)


def _load_basis_rows_xlsx(path: Path) -> list[BasisRow]:
    rows: list[list[str]] = []
    with zipfile.ZipFile(path) as zf:
        shared = _shared_strings(zf)
        sheet = zf.read("xl/worksheets/sheet1.xml")
    root = ET.fromstring(sheet)
    for raw_row in root.findall(".//x:sheetData/x:row", XLSX_NS):
        values: list[str] = []
        for cell in raw_row.findall("x:c", XLSX_NS):
            index = _col_index(cell.attrib.get("r", "A1"))
            while len(values) <= index:
                values.append("")
            values[index] = _cell_text(cell, shared)
        if any(values):
            rows.append(values)
    if not rows:
        return []
    headers = rows[0]
    result: list[BasisRow] = []
    for values in rows[1:]:
        row = {headers[i]: values[i] if i < len(values) else "" for i in range(len(headers))}
        if not row.get("RowId"):
            continue
        result.append(
            BasisRow(
                row_id=row.get("RowId", ""),
                system=row.get("分类体系", ""),
                file_name=row.get("依据文件名", ""),
                page=row.get("页码", ""),
                page_range=row.get("页码范围", ""),
                branch_no=row.get("技术分支编号", ""),
                ipcs=_split_lines(row.get("分类号数组", "")),
                excluded_ipcs=_split_lines(row.get("排除分类号数组", "")),
                keyword_phrases=_split_lines(row.get("关键词短语数组", "")),
                keyword_types=_split_lines(row.get("关键词类型数组", "")),
            )
        )
    return result


def _load_basis_rows_json(path: Path) -> list[BasisRow]:
    data = json.loads(path.read_text(encoding="utf-8"))
    result: list[BasisRow] = []
    for file_info in (data.get("files") or {}).values():
        for row in file_info.get("rows") or []:
            result.append(
                BasisRow(
                    row_id=f"{row.get('system','')}-{row.get('page','')}-{row.get('branch_no','')}-{row.get('ipc','')}",
                    system=str(row.get("system") or ""),
                    file_name=str(row.get("file") or ""),
                    page=str(row.get("page") or ""),
                    branch_no=str(row.get("branch_no") or ""),
                    ipcs=[str(row.get("ipc") or "")],
                    excluded_ipcs=[str(item) for item in row.get("excluded_ipcs") or []],
                    keyword_phrases=_split_lines(str(row.get("keyword_text") or "")),
                )
            )
    return result
