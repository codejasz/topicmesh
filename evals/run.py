import asyncio
from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from evals.benchmark import load_benchmark
from evals.database import prepare_test_database
from evals.dataset import Dataset, load_corpus
from evals.harness import Baseline, Report, evaluate, format_comparison, format_report, gate
from evals.systems import SYSTEMS
from topicmesh.config import Settings

EVALS = Path(__file__).parent


class Suite(StrEnum):
    retrieval = "retrieval"
    benchmark = "benchmark"


def main(
    suite: Annotated[Suite, typer.Option(help="benchmark downloads its data and has no gate")],
    system: Annotated[str, typer.Option(help=f"One of: {', '.join(SYSTEMS)}")] = "term-overlap",
    dataset: Annotated[Path, typer.Option()] = EVALS / "datasets" / "retrieval",
    baseline: Annotated[Path, typer.Option()] = EVALS / "baselines" / "retrieval.json",
    update_baseline: Annotated[
        bool, typer.Option("--update-baseline", help="Justify the update in the PR")
    ] = False,
) -> None:
    """Measure a retrieval system and fail when it is worse than the committed baseline."""
    if system not in SYSTEMS:
        raise typer.BadParameter(f"unknown system {system!r}")
    if suite is Suite.retrieval and not (dataset / "queries.jsonl").exists():
        raise typer.BadParameter(f"no golden set in {dataset}")
    data = load_benchmark() if suite is Suite.benchmark else Dataset.load(dataset)
    report = asyncio.run(_run(prepare_test_database(), data, system))
    _print(format_report(report))
    if suite is Suite.benchmark:
        return
    if update_baseline:
        baseline.parent.mkdir(parents=True, exist_ok=True)
        content = report.baseline().model_dump_json(indent=2) + "\n"
        baseline.write_text(content, encoding="utf-8", newline="\n")
        typer.echo(f"baseline written to {baseline}")
        return
    if not baseline.exists():
        raise typer.BadParameter(f"no baseline at {baseline}; create it with --update-baseline")
    reference = Baseline.model_validate_json(baseline.read_bytes())
    _print(format_comparison(reference, report))
    if reasons := gate(reference, report):
        _print(f"REGRESSION: {reason}" for reason in reasons)
        raise typer.Exit(1)
    typer.echo("gate passed")


async def _run(url: URL, dataset: Dataset, system: str) -> Report:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        # Never committed: the corpus must not leak into the tests or the next run.
        async with AsyncSession(engine) as session:
            return await measure(session, dataset, system)
    finally:
        await engine.dispose()


async def measure(session: AsyncSession, dataset: Dataset, system: str) -> Report:
    # Defaults only: the environment or a local .env must not change the measured chunking.
    settings = Settings.model_construct()
    await load_corpus(session, dataset.pages, settings)
    return await evaluate(dataset, system, await SYSTEMS[system](session))


def _print(lines: Iterable[str]) -> None:
    for line in lines:
        typer.echo(line)


if __name__ == "__main__":
    typer.run(main)
