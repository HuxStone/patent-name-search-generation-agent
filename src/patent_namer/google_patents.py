from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import quote

from .models import PatentRequest


@dataclass(slots=True)
class GooglePatentsSearch:
    query: str
    url: str


def build_google_patents_search(request: PatentRequest) -> GooglePatentsSearch:
    terms = _query_terms(request)
    parts: list[str] = []
    if terms:
        parts.append("(" + " OR ".join(f'"{_escape_term(term)}"' for term in terms) + ")")
    for classification in request.classifications:
        cpc = _classification_to_cpc(classification)
        if cpc and cpc not in parts:
            parts.append(cpc)
    parts.append("country:CN")
    query = " ".join(parts)
    return GooglePatentsSearch(query=query, url=f"https://patents.google.com/?q={quote(query)}")


def format_google_patents_search(search: GooglePatentsSearch) -> str:
    return f"Google Patents 检索式\n{search.query}\n\nGoogle Patents 链接\n{search.url}"


def _query_terms(request: PatentRequest) -> list[str]:
    source_terms = request.explicit_keywords or request.keywords
    terms: list[str] = []
    for term in source_terms:
        item = str(term or "").strip()
        if item and item not in terms:
            terms.append(item)
        if len(terms) >= 8:
            break
    if terms:
        return terms
    return [request.field.strip()] if request.field.strip() else []


def _classification_to_cpc(classification: str) -> str:
    value = re.sub(r"\s+", "", classification.upper())
    match = re.match(r"([A-HY]\d{2}[A-Z](?:\d+)?)", value)
    return f"CPC={match.group(1)}/low" if match else ""


def _escape_term(term: str) -> str:
    return term.replace('"', " ").strip()
