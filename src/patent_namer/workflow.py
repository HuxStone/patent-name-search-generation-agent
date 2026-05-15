from __future__ import annotations

from dataclasses import dataclass, field

from .cprs import CPRSClient
from .llm import DeepSeekRewriter
from .models import EligibilityMatch, PatentCandidate, PatentRequest, RewriteResult
from .parser import parse_request
from .priority import BasisRow, filter_priority_matches
from .preexam import JJSIPClient, _ipc_covers
from .scoring import rank_candidates
from .validator import validate_rewrite_result


@dataclass(slots=True)
class WorkflowResult:
    request: PatentRequest
    candidates: list[PatentCandidate] = field(default_factory=list)
    eligibility: list[EligibilityMatch] = field(default_factory=list)
    matches: dict[str, list[EligibilityMatch]] = field(default_factory=dict)
    rewrites: list[RewriteResult] = field(default_factory=list)
    status: str = "空闲"
    message: str = ""
    error: str = ""


class PatentWorkflow:
    def __init__(
        self,
        cprs: CPRSClient,
        basis_rows: list[BasisRow],
        jjsip: JJSIPClient,
        paths=None,
        rewriter: DeepSeekRewriter | None = None,
    ) -> None:
        self.cprs = cprs
        self.basis_rows = basis_rows
        self.jjsip = jjsip
        self.paths = paths
        self.rewriter = rewriter

    def search(self, request_or_text: PatentRequest | str) -> WorkflowResult:
        request = parse_request(request_or_text) if isinstance(request_or_text, str) else request_or_text
        result = WorkflowResult(request=request, status="检索中")
        if not self.cprs.username or not self.cprs.password:
            result.status = "需要配置"
            result.message = "请先在设置中配置 CPRS 账号密码。"
            return result
        try:
            self.cprs.login()
            query = _build_query(request)
            row_count = max(request.count * 8, 20)
            ranked = rank_candidates(self.cprs.search(query, row_count=row_count), request.keywords)
            result.candidates = ranked[: max(request.count * 5, 10)]
            if request.mode == "priority":
                self._apply_priority_filter(result)
            elif request.mode == "preexam":
                self._apply_preexam_filter(result)
            result.status = "候选待确认"
            result.message = "请勾选候选后生成名称简介。"
        except Exception as exc:
            result.status = "需要配置或人工处理"
            result.error = str(exc)
            result.message = str(exc)
        return result

    def _apply_priority_filter(self, result: WorkflowResult) -> None:
        kept: list[PatentCandidate] = []
        for candidate in result.candidates:
            matches = filter_priority_matches(self.basis_rows, candidate)
            result.matches[candidate.publication_no] = matches
            if matches:
                candidate.match_reasons.extend(match.reason for match in matches[:2])
                candidate.selectable = True
                kept.append(candidate)
                result.eligibility.extend(matches[:2])
        result.candidates = kept

    def _apply_preexam_filter(self, result: WorkflowResult) -> None:
        request = result.request
        kwd = request.classifications[0] if request.classifications else ""
        province = request.regions[0] if request.regions else ""
        city = request.regions[1] if len(request.regions) > 1 else ""
        county = request.regions[2] if len(request.regions) > 2 else ""
        preexam_result = self.jjsip.query_ipc(kwd=kwd, province=province, city=city, county=county)
        allowed = {item.classification for item in preexam_result.items}
        result.eligibility = [
            EligibilityMatch("preexam", item.classification, "", item.center, item.text)
            for item in preexam_result.items
        ]
        if not allowed:
            result.candidates = []
            result.message = "未从 JJSIP 查询到可用预审分类号。"
            return
        kept: list[PatentCandidate] = []
        for candidate in result.candidates:
            candidate_ipcs = set(candidate.ipcs)
            if candidate.main_ipc:
                candidate_ipcs.add(candidate.main_ipc)
            hit_classes = sorted(
                allowed_class
                for allowed_class in allowed
                if any(_ipc_covers(allowed_class, candidate_ipc) for candidate_ipc in candidate_ipcs)
            )
            matches = [
                EligibilityMatch("preexam", classification, "", "JJSIP", "候选分类号命中保护中心预审范围")
                for classification in hit_classes
            ]
            result.matches[candidate.publication_no] = matches
            if matches:
                candidate.match_reasons.extend(match.reason for match in matches[:2])
                kept.append(candidate)
        result.candidates = kept

    def rewrite_selected(
        self,
        mode: str,
        candidates: list[PatentCandidate],
        matches: dict[str, list[EligibilityMatch]],
    ) -> list[RewriteResult]:
        if not self.rewriter:
            raise RuntimeError("未配置改写器。")
        results: list[RewriteResult] = []
        for candidate in candidates:
            classification = ""
            if mode in {"priority", "preexam"}:
                match_list = matches.get(candidate.publication_no) or []
                classification = match_list[0].classification if match_list else candidate.main_ipc
            rewrite = self.rewriter.rewrite(mode, candidate, classification)
            rewrite.validation_errors = validate_rewrite_result(mode, rewrite)
            results.append(rewrite)
        return results


def _build_query(request: PatentRequest) -> str:
    parts = [request.field, "发明专利"]
    parts.extend(request.classifications)
    parts.extend(request.keywords[:4])
    return " ".join(part for part in parts if part)
