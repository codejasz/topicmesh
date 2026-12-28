from evals.stats import bootstrap_ci, paired_randomization_p


def test_bootstrap_ci_is_reproducible_and_contains_the_mean() -> None:
    scores = [0.0, 1.0] * 30
    low, high = bootstrap_ci(scores, seed=7)
    assert (low, high) == bootstrap_ci(scores, seed=7)
    assert low < 0.5 < high


def test_bootstrap_ci_matches_the_normal_approximation() -> None:
    low, high = bootstrap_ci([0.0, 1.0] * 200, seed=7)
    assert abs(low - 0.451) < 0.01
    assert abs(high - 0.549) < 0.01


def test_identical_systems_are_not_a_win() -> None:
    scores = [0.0, 1.0] * 30
    assert paired_randomization_p(scores, scores, seed=7) == 1.0


def test_consistent_improvement_is_significant() -> None:
    assert paired_randomization_p([1.0] * 30, [0.0] * 30, seed=7) < 0.05


def test_p_value_matches_the_exact_sign_flip_distribution() -> None:
    # Of the 2**4 sign assignments only the two one-sided extremes reach the observed mean.
    assert abs(paired_randomization_p([1.0] * 4, [0.0] * 4, seed=7) - 2 / 16) < 0.02
