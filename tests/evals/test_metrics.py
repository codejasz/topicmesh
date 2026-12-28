import pytest

from evals.metrics import dedupe_to_pages, mrr_at_k, ndcg_at_k, recall_at_k

GRADES = {"a": 3, "b": 2}


def test_dedupe_keeps_first_occurrence() -> None:
    assert dedupe_to_pages(["a", "b", "a", "c"]) == ["a", "b", "c"]


def test_recall_counts_relevant_pages_in_top_k() -> None:
    assert recall_at_k(["a", "x", "b"], GRADES, k=1) == 0.5
    assert recall_at_k(["a", "x", "b"], GRADES, k=3) == 1.0


def test_merely_related_page_is_not_relevant() -> None:
    assert recall_at_k(["c"], {"a": 3, "c": 1}, k=1) == 0.0


def test_recall_is_undefined_without_a_relevant_page() -> None:
    with pytest.raises(ValueError, match="no relevant page"):
        recall_at_k(["c"], {"c": 1}, k=1)


def test_mrr_uses_first_relevant_rank() -> None:
    assert mrr_at_k(["x", "b", "a"], GRADES, k=10) == 0.5


def test_mrr_ignores_ranks_beyond_k() -> None:
    assert mrr_at_k(["x", "y", "a"], GRADES, k=2) == 0.0


def test_ndcg_is_one_for_ideal_order_and_lower_when_swapped() -> None:
    assert ndcg_at_k(["a", "b"], GRADES, k=5) == pytest.approx(1.0)
    assert ndcg_at_k(["b", "a"], GRADES, k=5) < 1.0
