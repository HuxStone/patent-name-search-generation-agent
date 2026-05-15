from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class PatentRequest:
    mode: str
    raw_text: str
    field: str
    count: int = 1
    regions: list[str] = field(default_factory=list)
    classifications: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    explicit_keywords: list[str] = field(default_factory=list)
    protection_center: str = ""


@dataclass(slots=True)
class PatentCandidate:
    title: str
    publication_no: str
    abstract: str
    main_ipc: str
    ipcs: list[str]
    patent_type: str
    source: str
    applicant: str = ""
    application_no: str = ""
    publication_date: str = ""
    match_reasons: list[str] = field(default_factory=list)
    score: int = 0
    selectable: bool = True

    @property
    def classification(self) -> str:
        return self.main_ipc or ("; ".join(self.ipcs) if self.ipcs else "")

    @property
    def hit_reason(self) -> str:
        return "；".join(self.match_reasons)


@dataclass(slots=True)
class EligibilityMatch:
    kind: str
    classification: str
    keyword: str
    source: str
    reason: str


@dataclass(slots=True)
class RewriteResult:
    title: str
    classification: str
    intro: str
    validation_errors: list[str] = field(default_factory=list)


@dataclass(slots=True)
class BasisRow:
    row_id: str
    system: str
    file_name: str
    page: str
    branch_no: str
    ipcs: list[str]
    excluded_ipcs: list[str] = field(default_factory=list)
    keyword_phrases: list[str] = field(default_factory=list)
    keyword_types: list[str] = field(default_factory=list)
    page_range: str = ""


@dataclass(slots=True)
class PreexamItem:
    center: str
    classification: str
    text: str


@dataclass(slots=True)
class PreexamResult:
    query_key: str
    raw_html: str
    items: list[PreexamItem]
    from_cache: bool = False


@dataclass(slots=True)
class ProtectionCenter:
    center: str
    region: str = ""
    detail_url: str = ""
    text: str = ""

    @property
    def display(self) -> str:
        return f"{self.center}（{self.region}）" if self.region else self.center


@dataclass(slots=True)
class ProtectionCenterResult:
    query_key: str
    raw_html: str
    centers: list[ProtectionCenter]
    from_cache: bool = False


@dataclass(slots=True)
class PreexamClass:
    classification: str
    class_name: str
    center: str = ""
    detail_url: str = ""

    @property
    def display(self) -> str:
        return f"{self.classification} {self.class_name}".strip()
