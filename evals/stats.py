from collections.abc import Sequence
from random import Random
from statistics import fmean

RESAMPLES = 10_000


def bootstrap_ci(
    scores: Sequence[float], *, seed: int, resamples: int = RESAMPLES
) -> tuple[float, float]:
    """Return the 95% percentile bootstrap interval of the mean."""
    rng = Random(seed)
    means = sorted(fmean(rng.choices(scores, k=len(scores))) for _ in range(resamples))
    tail = round(resamples * 0.025)
    return means[tail], means[-tail - 1]


def paired_randomization_p(
    left: Sequence[float], right: Sequence[float], *, seed: int, resamples: int = RESAMPLES
) -> float:
    """Return the two-sided p-value of a paired sign-flip test on per-query scores."""
    differences = [a - b for a, b in zip(left, right, strict=True)]
    # Ties do not change under a sign flip.
    differences = [difference for difference in differences if difference]
    observed = abs(sum(differences)) - 1e-9
    rng = Random(seed)
    extreme = sum(
        abs(sum(d if rng.random() < 0.5 else -d for d in differences)) >= observed
        for _ in range(resamples)
    )
    # The observed assignment counts as one sample, so p is never 0.
    return (extreme + 1) / (resamples + 1)
