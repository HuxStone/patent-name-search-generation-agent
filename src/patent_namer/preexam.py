from __future__ import annotations

import html
import json
import re
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

import requests

from .models import PreexamClass, PreexamItem, PreexamResult, ProtectionCenter, ProtectionCenterResult


BASE_URL = "http://www.jjsip.com"
IPC_RE = re.compile(r"\b[A-HY]\d{2}[A-Z](?:\s*\d+/\d+)?\b", re.I)
DETAIL_LINK_RE = re.compile(r'href=["\'](?P<href>/index\.php/news/biaoge/id/\d+\.html)["\']', re.I)
OPTION_RE = re.compile(r"<option[^>]+value=['\"]?(?P<value>[^'\" >]+)['\"]?[^>]*>(?P<label>.*?)</option>", re.I | re.S)


class Transport(Protocol):
    def get(self, url: str, params: dict | None = None, timeout: int = 20) -> str: ...

    def post(self, url: str, data: dict | None = None, timeout: int = 20) -> str: ...


class RequestsTransport:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0"})

    def get(self, url: str, params: dict | None = None, timeout: int = 20) -> str:
        response = self.session.get(url, params=params, timeout=timeout)
        response.raise_for_status()
        response.encoding = response.apparent_encoding or response.encoding or "utf-8"
        return response.text

    def post(self, url: str, data: dict | None = None, timeout: int = 20) -> str:
        response = self.session.post(url, data=data, timeout=timeout)
        response.raise_for_status()
        response.encoding = response.apparent_encoding or response.encoding or "utf-8"
        return response.text


class PreexamCache:
    def __init__(self, path: Path, ttl_days: int = 30) -> None:
        self.path = path
        self.ttl_days = ttl_days

    def get(self, key: str) -> PreexamResult | None:
        data = self._read()
        payload = data.get(key)
        if not payload:
            return None
        cached_at = payload.get("cached_at")
        if cached_at:
            try:
                timestamp = datetime.fromisoformat(cached_at)
                if datetime.now(timezone.utc) - timestamp > timedelta(days=self.ttl_days):
                    return None
            except ValueError:
                pass
        return PreexamResult(
            query_key=key,
            raw_html=payload.get("raw_html", ""),
            items=[PreexamItem(**item) for item in payload.get("items", [])],
            from_cache=True,
        )

    def get_centers(self, key: str) -> ProtectionCenterResult | None:
        data = self._read()
        payload = data.get(key)
        if not payload:
            return None
        centers = payload.get("centers") or []
        if not centers:
            return None
        if any(not item.get("detail_url") for item in centers if isinstance(item, dict)):
            return None
        cached_at = payload.get("cached_at")
        if cached_at:
            try:
                timestamp = datetime.fromisoformat(cached_at)
                if datetime.now(timezone.utc) - timestamp > timedelta(days=self.ttl_days):
                    return None
            except ValueError:
                pass
        return ProtectionCenterResult(
            query_key=key,
            raw_html=payload.get("raw_html", ""),
            centers=[ProtectionCenter(**item) for item in centers],
            from_cache=True,
        )

    def get_city_index(self) -> list[dict] | None:
        payload = self._read().get("city_index|all")
        if not payload:
            return None
        cached_at = payload.get("cached_at")
        if cached_at:
            try:
                timestamp = datetime.fromisoformat(cached_at)
                if datetime.now(timezone.utc) - timestamp > timedelta(days=self.ttl_days):
                    return None
            except ValueError:
                pass
        cities = payload.get("cities")
        return cities if isinstance(cities, list) else None

    def get_classes(self, key: str) -> list[PreexamClass] | None:
        payload = self._read().get(key)
        if not payload:
            return None
        classes = payload.get("classes") or []
        if not classes:
            return None
        cached_at = payload.get("cached_at")
        if cached_at:
            try:
                timestamp = datetime.fromisoformat(cached_at)
                if datetime.now(timezone.utc) - timestamp > timedelta(days=self.ttl_days):
                    return None
            except ValueError:
                pass
        return [PreexamClass(**item) for item in classes]

    def set(self, result: PreexamResult) -> None:
        data = self._read()
        data[result.query_key] = {
            "raw_html": result.raw_html,
            "items": [asdict(item) for item in result.items],
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def set_centers(self, result: ProtectionCenterResult) -> None:
        data = self._read()
        data[result.query_key] = {
            "raw_html": result.raw_html,
            "centers": [asdict(item) for item in result.centers],
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def set_city_index(self, cities: list[dict]) -> None:
        data = self._read()
        data["city_index|all"] = {
            "cities": cities,
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def set_classes(self, key: str, classes: list[PreexamClass], raw_html: str = "") -> None:
        data = self._read()
        data[key] = {
            "raw_html": raw_html,
            "classes": [asdict(item) for item in classes],
            "cached_at": datetime.now(timezone.utc).isoformat(),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _read(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}


class JJSIPClient:
    def __init__(self, transport: Transport | None = None, cache: PreexamCache | None = None) -> None:
        self.transport = transport or RequestsTransport()
        self.cache = cache

    def query_ipc(
        self,
        kwd: str = "",
        province: str = "",
        city: str = "",
        county: str = "",
        refresh: bool = False,
    ) -> PreexamResult:
        original_kwd = kwd.strip().upper()
        query_kwd = _jjsip_kwd(original_kwd)
        key = "|".join([original_kwd, province.strip(), city.strip(), county.strip()])
        if self.cache and not refresh:
            cached = self.cache.get(key)
            if cached:
                return cached
        raw_html = self._post_query(query_kwd, province, city, county)
        items = parse_preexam_items(self._with_details(raw_html))
        if not items and any([province, city, county]) and not _looks_like_id(province):
            province_id, city_id, county_id = self._resolve_area_ids(province, city, county)
            raw_html = self._post_query(query_kwd, province_id, city_id, county_id)
            items = parse_preexam_items(self._with_details(raw_html))
        if original_kwd:
            items = [item for item in items if _ipc_covers(item.classification, original_kwd)]
        result = PreexamResult(query_key=key, raw_html=raw_html, items=items)
        if self.cache:
            self.cache.set(result)
        return result

    def query_centers(self, query: str = "", refresh: bool = False) -> ProtectionCenterResult:
        clean_query = re.sub(r"\s+", "", query or "")
        key = f"centers|{clean_query}"
        if self.cache and not refresh:
            cached = self.cache.get_centers(key)
            if cached:
                return cached
        raw_html = ""
        centers: list[ProtectionCenter] = []
        if clean_query:
            index_html = self.transport.get(f"{BASE_URL}/index.php/news/index/cid/104.html")
            province_id, province_name = _find_option(index_html, clean_query)
            if province_id:
                raw_html = self._post_query("", province_id, "", "")
                centers = parse_protection_centers(raw_html, region=province_name or clean_query)
            else:
                raw_html, centers = self._query_center_index(clean_query, index_html)
        result = ProtectionCenterResult(query_key=key, raw_html=raw_html, centers=centers)
        if self.cache:
            self.cache.set_centers(result)
        return result

    def query_center_classes(self, center: ProtectionCenter, refresh: bool = False) -> list[PreexamClass]:
        if not center.detail_url:
            return []
        key = f"classes|{center.detail_url}"
        if self.cache and not refresh:
            cached = self.cache.get_classes(key)
            if cached is not None:
                return cached
        raw_html = self.transport.get(_absolute_url(center.detail_url))
        classes = parse_preexam_classes(
            raw_html,
            center=center.center,
            detail_url=center.detail_url,
        )
        if self.cache:
            self.cache.set_classes(key, classes, raw_html)
        return classes

    def _query_center_index(self, query: str, index_html: str) -> tuple[str, list[ProtectionCenter]]:
        chunks: list[str] = []
        centers: list[ProtectionCenter] = []
        for city in self._city_index(index_html):
            city_name = str(city.get("city") or "")
            city_compact = re.sub(r"\s+", "", city_name)
            if query not in city_compact and city_compact not in query:
                continue
            raw_html = self._post_query("", str(city.get("province_id") or ""), str(city.get("city_id") or ""), "")
            chunks.append(raw_html)
            centers.extend(
                parse_protection_centers(
                    raw_html,
                    region=f"{city.get('province') or ''} {city_name}".strip(),
                )
            )
        if centers:
            return "\n".join(chunks), _dedupe_centers(centers)
        for province_id, province_name in _option_pairs(index_html):
            province_raw_html = self._post_query("", province_id, "", "")
            chunks.append(province_raw_html)
            for center in parse_protection_centers(province_raw_html, region=province_name):
                compact = re.sub(r"\s+", "", f"{center.center}{center.region}")
                if query in compact or compact in query:
                    centers.append(center)
        return "\n".join(chunks), _dedupe_centers(centers)

    def _city_index(self, index_html: str) -> list[dict]:
        if self.cache:
            cached = self.cache.get_city_index()
            if cached is not None:
                return cached
        cities: list[dict] = []
        for province_id, province_name in _option_pairs(index_html):
            city_html = self.transport.get(f"{BASE_URL}/index.php/news/ajax_city.html", params={"id": province_id})
            for city_id, city_name in _option_pairs(city_html):
                cities.append(
                    {
                        "province_id": province_id,
                        "province": province_name,
                        "city_id": city_id,
                        "city": city_name,
                    }
                )
        if self.cache:
            self.cache.set_city_index(cities)
        return cities

    def _post_query(self, kwd: str, province: str, city: str, county: str) -> str:
        return self.transport.post(
            f"{BASE_URL}/index.php/news/ajax_ipc.html",
            data={"kwd": kwd, "s_province": province, "s_city": city, "s_county": county},
        )

    def _with_details(self, raw_html: str) -> str:
        detail_chunks = [raw_html]
        for href in _extract_detail_links(raw_html):
            detail_chunks.append(self.transport.get(f"{BASE_URL}{href}"))
        return "\n".join(detail_chunks)

    def _resolve_area_ids(self, province: str, city: str, county: str) -> tuple[str, str, str]:
        province_id = _find_option_value(
            self.transport.get(f"{BASE_URL}/index.php/news/index/cid/104.html"),
            province,
        )
        if not province_id:
            return province, city, county
        city_id = ""
        county_id = ""
        if city:
            city_id = _find_option_value(
                self.transport.get(f"{BASE_URL}/index.php/news/ajax_city.html", params={"id": province_id}),
                city,
            )
        if county and city_id:
            county_id = _find_option_value(
                self.transport.get(f"{BASE_URL}/index.php/news/ajax_area.html", params={"id": city_id}),
                county,
            )
        return province_id, city_id or city, county_id or county


def parse_preexam_items(raw_html: str) -> list[PreexamItem]:
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw_html or ""))
    text = re.sub(r"\s+", " ", text).strip()
    classes = []
    for match in IPC_RE.finditer(text):
        value = match.group(0).upper().replace(" ", "")
        if value not in classes:
            classes.append(value)
    center_match = re.search(r"([\u4e00-\u9fff]{2,30}保护中心)", text)
    center = center_match.group(1) if center_match else ""
    return [PreexamItem(center=center, classification=item, text=text) for item in classes]


def parse_preexam_classes(raw_html: str, center: str = "", detail_url: str = "") -> list[PreexamClass]:
    rows = _table_rows(raw_html)
    result: list[PreexamClass] = []
    for cells in rows:
        classification, class_name = _classification_row(cells)
        if not classification or not class_name:
            continue
        result.append(
            PreexamClass(
                classification=classification,
                class_name=class_name,
                center=center,
                detail_url=detail_url,
            )
        )
    return _dedupe_preexam_classes(result)


def _classification_row(cells: list[str]) -> tuple[str, str]:
    for index, cell in enumerate(cells):
        classification = _clean_classification(cell)
        if not re.fullmatch(r"[A-HY]\d{2}[A-Z](?:\d+/\d+)?", classification):
            continue
        for class_name in cells[index + 1 :]:
            class_name = class_name.strip()
            if class_name and class_name not in {"类名", "-->"}:
                return classification, class_name
    return "", ""


def parse_protection_centers(raw_html: str, region: str = "") -> list[ProtectionCenter]:
    centers: list[ProtectionCenter] = []
    for li_match in re.finditer(r"<li\b[^>]*>(?P<body>.*?)</li>", raw_html or "", re.I | re.S):
        body = li_match.group("body")
        center_match = re.search(r"<h3[^>]*>(?P<center>.*?)</h3>", body, re.I | re.S)
        if not center_match:
            continue
        center = html.unescape(re.sub(r"<[^>]+>", "", center_match.group("center"))).strip()
        link_match = DETAIL_LINK_RE.search(body)
        detail_url = link_match.group("href") if link_match else ""
        if center:
            centers.append(ProtectionCenter(center=center, region=region, detail_url=detail_url, text=center))
    if not centers:
        text = html.unescape(re.sub(r"<[^>]+>", " ", raw_html or ""))
        text = re.sub(r"\s+", " ", text).strip()
        for match in re.finditer(r"([\u4e00-\u9fff]{2,40}(?:知识产权)?保护中心)", text):
            centers.append(ProtectionCenter(center=match.group(1), region=region, text=text))
    return _dedupe_centers(centers)


def _table_rows(raw_html: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for row_match in re.finditer(r"<tr\b[^>]*>(?P<row>.*?)</tr>", raw_html or "", re.I | re.S):
        cells: list[str] = []
        for cell_match in re.finditer(r"<t[dh]\b[^>]*>(?P<cell>.*?)</t[dh]>", row_match.group("row"), re.I | re.S):
            cell = html.unescape(re.sub(r"<[^>]+>", " ", cell_match.group("cell")))
            cells.append(re.sub(r"\s+", " ", cell).strip())
        if cells:
            rows.append(cells)
    return rows


def _clean_classification(value: str) -> str:
    return re.sub(r"\s+", "", value or "").upper().strip("，,、；;。")


def _dedupe_preexam_classes(classes: list[PreexamClass]) -> list[PreexamClass]:
    seen: set[str] = set()
    result: list[PreexamClass] = []
    for item in classes:
        if item.classification not in seen:
            seen.add(item.classification)
            result.append(item)
    return result


def _extract_detail_links(raw_html: str) -> list[str]:
    links: list[str] = []
    for match in DETAIL_LINK_RE.finditer(raw_html or ""):
        href = match.group("href")
        if href not in links:
            links.append(href)
    return links


def _absolute_url(url: str) -> str:
    if url.startswith("http://") or url.startswith("https://"):
        return url
    if url.startswith("/"):
        return f"{BASE_URL}{url}"
    return f"{BASE_URL}/{url}"


def _find_option_value(raw_html: str, name: str) -> str:
    target = re.sub(r"\s+", "", name or "")
    if not target:
        return ""
    for match in OPTION_RE.finditer(raw_html or ""):
        label = html.unescape(re.sub(r"<[^>]+>", "", match.group("label")))
        compact = re.sub(r"\s+", "", label)
        if target in compact or compact in target:
            return html.unescape(match.group("value")).strip()
    return ""


def _find_option(raw_html: str, name: str) -> tuple[str, str]:
    target = re.sub(r"\s+", "", name or "")
    if not target:
        return "", ""
    for value, label in _option_pairs(raw_html):
        compact = re.sub(r"\s+", "", label)
        if target in compact or compact in target:
            return value, label
    return "", ""


def _option_pairs(raw_html: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for match in OPTION_RE.finditer(raw_html or ""):
        label = html.unescape(re.sub(r"<[^>]+>", "", match.group("label"))).strip()
        value = html.unescape(match.group("value")).strip()
        if value and label and label not in {"请选择城市", "请选择区/县"}:
            pairs.append((value, label))
    return pairs


def _dedupe_centers(centers: list[ProtectionCenter]) -> list[ProtectionCenter]:
    seen: set[tuple[str, str]] = set()
    result: list[ProtectionCenter] = []
    for center in centers:
        key = (center.center, center.region)
        if center.center and key not in seen:
            seen.add(key)
            result.append(center)
    return result


def _jjsip_kwd(value: str) -> str:
    match = re.search(r"\b([A-HY]\d{2}[A-Z])", value or "", re.I)
    return match.group(1).upper() if match else value


def _looks_like_id(value: str) -> bool:
    return bool(re.fullmatch(r"\d+", value or ""))


def _ipc_covers(scope: str, query: str) -> bool:
    scope = (scope or "").upper().replace(" ", "")
    query = (query or "").upper().replace(" ", "")
    return bool(scope and query and (scope == query or query.startswith(scope) or scope.startswith(query)))
