import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from evals.dataset import Dataset, GoldenQuery, load_corpus
from evals.harness import Baseline, evaluate, format_comparison, format_report, gate
from evals.run import measure
from evals.systems import term_overlap
from topicmesh.config import Settings
from topicmesh.models import Chunk

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def dataset() -> Dataset:
    return Dataset.load(FIXTURES / "retrieval")


@pytest.fixture
def baseline() -> Baseline:
    return Baseline.model_validate_json((FIXTURES / "baseline.json").read_bytes())


async def test_committed_baseline_is_reproduced(
    session: AsyncSession, dataset: Dataset, baseline: Baseline
) -> None:
    report = await measure(session, dataset, "term-overlap")
    assert report.metrics == pytest.approx(baseline.metrics)
    assert gate(baseline, report) == []


async def test_reversed_ranking_fails_the_gate(
    session: AsyncSession, dataset: Dataset, baseline: Baseline
) -> None:
    await load_corpus(session, dataset.pages, Settings.model_construct())
    rank = await term_overlap(session)

    async def reversed_rank(site: str, query: str) -> list[str]:
        return (await rank(site, query))[::-1]

    report = await evaluate(dataset, "reversed", reversed_rank)
    assert any("mrr@10" in reason for reason in gate(baseline, report))
    assert "'schody dębowe': " in "\n".join(format_comparison(baseline, report))


async def test_changed_dataset_needs_a_new_baseline(
    session: AsyncSession, dataset: Dataset, baseline: Baseline
) -> None:
    report = await measure(session, dataset, "term-overlap")
    stale = baseline.model_copy(update={"fingerprint": "other"})
    assert "update the baseline" in gate(stale, report)[0]


async def test_queries_without_a_relevant_page_are_listed_not_scored(
    session: AsyncSession, dataset: Dataset
) -> None:
    report = await measure(session, dataset, "term-overlap")
    assert report.without_relevant_page == ["f13"]
    assert "f13" not in report.per_query
    assert "left out, no relevant page: f13" in list(format_report(report))


async def test_corpus_goes_through_the_boilerplate_pass(
    session: AsyncSession, dataset: Dataset
) -> None:
    await load_corpus(session, dataset.pages, Settings.model_construct())
    query = select(func.count()).select_from(Chunk).where(Chunk.is_boilerplate)
    assert await session.scalar(query) == 5


def test_grade_for_a_page_outside_the_corpus_is_rejected(dataset: Dataset) -> None:
    with pytest.raises(ValueError, match="outside the corpus"):
        Dataset("broken", dataset.pages[1:], dataset.queries, "")


def test_search_console_metrics_are_rejected() -> None:
    line = (FIXTURES / "retrieval" / "queries.jsonl").read_text(encoding="utf-8").splitlines()[0]
    with pytest.raises(ValidationError, match="clicks"):
        GoldenQuery.model_validate(json.loads(line) | {"clicks": 12})


@pytest.mark.parametrize("site", ["https://stolarnia.test", "https://Stolarnia.test/"])
def test_site_in_another_spelling_is_rejected(site: str) -> None:
    line = (FIXTURES / "retrieval" / "queries.jsonl").read_text(encoding="utf-8").splitlines()[0]
    with pytest.raises(ValidationError, match="site"):
        GoldenQuery.model_validate(json.loads(line) | {"site": site})
