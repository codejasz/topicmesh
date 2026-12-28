"""Page-level retrieval metrics on the UMBRELA 0-3 scale."""

from collections.abc import Iterable, Mapping, Sequence
from math import log2

RELEVANT_FROM = 2


def dedupe_to_pages(ranking: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(ranking))


def relevant_pages(grades: Mapping[str, int]) -> set[str]:
    return {page for page, grade in grades.items() if grade >= RELEVANT_FROM}


def recall_at_k(ranking: Sequence[str], grades: Mapping[str, int], *, k: int) -> float:
    relevant = relevant_pages(grades)
    if not relevant:
        raise ValueError("recall is undefined for a query with no relevant page")
    return len(relevant.intersection(ranking[:k])) / len(relevant)


def mrr_at_k(ranking: Sequence[str], grades: Mapping[str, int], *, k: int) -> float:
    relevant = relevant_pages(grades)
    return next((1 / rank for rank, page in enumerate(ranking[:k], 1) if page in relevant), 0.0)


def ndcg_at_k(ranking: Sequence[str], grades: Mapping[str, int], *, k: int) -> float:
    """Use the grade itself as gain, as trec_eval does. Ungraded pages count as 0."""
    ideal = _dcg(sorted(grades.values(), reverse=True)[:k])
    if ideal == 0:
        raise ValueError("nDCG is undefined for a query without a graded page above 0")
    return _dcg([grades.get(page, 0) for page in ranking[:k]]) / ideal


def _dcg(gains: Sequence[int]) -> float:
    return sum(gain / log2(rank + 1) for rank, gain in enumerate(gains, 1))
