from evals.harness import check_regression


def test_gate_tolerates_one_query_and_fails_beyond_it() -> None:
    baseline = {"recall@5": 0.80}
    assert check_regression(baseline, {"recall@5": 0.79}, n_queries=60) == []
    assert check_regression(baseline, {"recall@5": 0.75}, n_queries=60) == ["recall@5"]


def test_gate_tolerates_a_drop_of_exactly_one_query() -> None:
    assert check_regression({"recall@5": 0.8}, {"recall@5": 0.7}, n_queries=10) == []


def test_missing_metric_is_a_regression() -> None:
    assert check_regression({"recall@5": 0.8}, {}, n_queries=10) == ["recall@5"]
