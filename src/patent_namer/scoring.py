from __future__ import annotations

from .models import PatentCandidate


NON_INVENTION_TERMS = ("实用新型", "外观设计", "外观", "软件著作权")


def is_invention(candidate: PatentCandidate) -> bool:
    patent_type = candidate.patent_type or ""
    title = candidate.title or ""
    return "发明" in patent_type and not any(term in patent_type or term in title for term in NON_INVENTION_TERMS)


def filter_invention_candidates(candidates: list[PatentCandidate]) -> list[PatentCandidate]:
    return [candidate for candidate in candidates if is_invention(candidate)]


def score_candidate(candidate: PatentCandidate, keywords: list[str]) -> int:
    text = f"{candidate.title} {candidate.abstract} {' '.join(candidate.ipcs)}".lower()
    score = 20 if is_invention(candidate) else -100
    score += 15 if len(candidate.abstract) >= 20 else -15
    for keyword in keywords:
        if keyword and keyword.lower() in text:
            score += 12
    if candidate.main_ipc:
        score += 8
    if candidate.publication_no:
        score += 4
    return score


def rank_candidates(candidates: list[PatentCandidate], keywords: list[str]) -> list[PatentCandidate]:
    filtered = filter_invention_candidates(candidates)
    for candidate in filtered:
        candidate.score = score_candidate(candidate, keywords)
    return sorted(filtered, key=lambda item: item.score, reverse=True)
