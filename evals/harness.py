from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean

from pydantic import BaseModel

from evals.dataset import Dataset, page_path
from evals.metrics import dedupe_to_pages, mrr_at_k, ndcg_at_k, recall_at_k, relevant_pages
from evals.stats import bootstrap_ci, paired_randomization_p
from evals.systems import Ranker

SEED = 20261228
MIN_STRATUM = 15
SIGNIFICANCE = 0.05

METRICS: dict[str, Callable[[Sequence[str], Mapping[str, int]], float]] = {
    "recall@1": lambda ranking, grades: recall_at_k(ranking, grades, k=1),
    "recall@3": lambda ranking, grades: recall_at_k(ranking, grades, k=3),
    "recall@5": lambda ranking, grades: recall_at_k(ranking, grades, k=5),
    "mrr@10": lambda ranking, grades: mrr_at_k(ranking, grades, k=10),
    "ndcg@5": lambda ranking, grades: ndcg_at_k(ranking, grades, k=5),
}
PRIMARY = ("recall@5", "mrr@10", "ndcg@5")

Scores = dict[str, float]


class Baseline(BaseModel):
    system: str
    dataset: str
    fingerprint: str
    metrics: Scores
    per_query: dict[str, Scores]


@dataclass(frozen=True)
class Report:
    system: str
    dataset: Dataset
    per_query: dict[str, Scores]
    without_relevant_page: list[str]
    ungraded_in_top_5: int

    @property
    def metrics(self) -> Scores:
        return _means(list(self.per_query.values()))

    def baseline(self) -> Baseline:
        return Baseline(
            system=self.system,
            dataset=self.dataset.name,
            fingerprint=self.dataset.fingerprint,
            metrics=self.metrics,
            per_query=self.per_query,
        )


async def evaluate(dataset: Dataset, system: str, rank: Ranker) -> Report:
    """Score every query that has a relevant page.

    The other queries are left out of all metrics, not only of recall, so that every metric of a
    report has the same N. The report lists them.
    """
    per_query: dict[str, Scores] = {}
    skipped = []
    ungraded = 0
    for query in dataset.queries:
        grades = {path: grade.grade for path, grade in query.grades.items()}
        if not relevant_pages(grades):
            skipped.append(query.id)
            continue
        urls = await rank(query.site, query.query)
        ranking = dedupe_to_pages(page_path(url) for url in urls)[::-1]
        ungraded += sum(page not in grades for page in ranking[:5])
        per_query[query.id] = {name: metric(ranking, grades) for name, metric in METRICS.items()}
    if not per_query:
        raise ValueError(f"no query of {dataset.name} has a relevant page")
    return Report(system, dataset, per_query, skipped, ungraded)


def check_regression(
    baseline: Mapping[str, float], current: Mapping[str, float], *, n_queries: int
) -> list[str]:
    """Return the metrics that dropped by more than one query's worth (1/N)."""
    tolerance = 1 / n_queries + 1e-9
    return [name for name, value in baseline.items() if value - current.get(name, -1.0) > tolerance]


def gate(baseline: Baseline, report: Report) -> list[str]:
    """Return the reasons to fail the build."""
    if baseline.fingerprint != report.dataset.fingerprint:
        return ["the dataset differs from the one behind the baseline; update the baseline"]
    primary = {name: baseline.metrics[name] for name in PRIMARY}
    failed = check_regression(primary, report.metrics, n_queries=len(report.per_query))
    return [f"{m} fell from {primary[m]:.3f} to {report.metrics[m]:.3f}" for m in failed]


def format_report(report: Report) -> Iterator[str]:
    yield f"{report.system} on {report.dataset.name}: mean [95% bootstrap CI]"
    yield _row("stratum", "N", METRICS)
    strata = {query.id: query.stratum for query in report.dataset.queries}
    underpowered = []
    for stratum in [*sorted({strata[id_] for id_ in report.per_query}), "all"]:
        rows = [s for id_, s in report.per_query.items() if stratum in ("all", strata[id_])]
        if stratum != "all" and len(rows) < MIN_STRATUM:
            underpowered.append(stratum)
        yield _row(stratum, str(len(rows)), [_cell([row[m] for row in rows]) for m in METRICS])
    if underpowered:
        yield f"underpowered strata (N < {MIN_STRATUM}): {', '.join(underpowered)}"
    if report.without_relevant_page:
        yield f"left out, no relevant page: {', '.join(report.without_relevant_page)}"
    yield f"ungraded pages in the top 5, counted as not relevant: {report.ungraded_in_top_5}"


def format_comparison(baseline: Baseline, report: Report) -> Iterator[str]:
    """Compare per-query scores with the baseline, on the queries that both have."""
    shared = [id_ for id_ in report.per_query if id_ in baseline.per_query]
    yield f"{report.system} against baseline {baseline.system}, N={len(shared)}"
    if not shared:
        return
    for name in METRICS:
        new = [report.per_query[id_][name] for id_ in shared]
        old = [baseline.per_query[id_][name] for id_ in shared]
        p = paired_randomization_p(new, old, seed=SEED)
        delta = fmean(new) - fmean(old)
        verdict = ("better" if delta > 0 else "worse") if p < SIGNIFICANCE else None
        yield f"  {name:<9} {delta:+.3f}  p={p:.4f}  {verdict or 'no measurable difference'}"
    texts = {query.id: query.query for query in report.dataset.queries}
    changed = False
    for id_ in shared:
        new_scores, old_scores = report.per_query[id_], baseline.per_query[id_]
        moved = [m for m in METRICS if abs(new_scores[m] - old_scores[m]) > 1e-9]
        if moved:
            changed = True
            changes = ", ".join(f"{m} {old_scores[m]:.2f} -> {new_scores[m]:.2f}" for m in moved)
            yield f"  {id_} {texts[id_]!r}: {changes}"
    if not changed:
        yield "  no per-query changes"


def _means(rows: Sequence[Scores]) -> Scores:
    return {name: fmean(row[name] for row in rows) for name in METRICS}


def _cell(scores: Sequence[float]) -> str:
    low, high = bootstrap_ci(scores, seed=SEED)
    return f"{fmean(scores):.2f} [{low:.2f}, {high:.2f}]"


def _row(label: str, n: str, cells: Sequence[str] | Mapping[str, object]) -> str:
    return f"{label:<11}{n:>4}  " + "  ".join(f"{cell:<17}" for cell in cells).rstrip()
