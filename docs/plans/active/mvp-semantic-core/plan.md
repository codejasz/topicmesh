# topicmesh MVP semantic core — Implementation Plan

> **Spec:** [spec.md](./spec.md)
> **Previous phase:** none — new project
> **Status:** IN PROGRESS
> **Created:** 2026-12-27

**Goal:** Ship a self-hostable service that answers four small-site SEO questions through retrieval, with quality measured by evals and LLM cost visible per request.

**Architecture:** Site pages, competitor pages and Search Console queries are ingested into PostgreSQL 19 + pgvector as heading-based chunks. Lexical (Snowball `polish`) and dense retrieval are fused with RRF, and links, cannibalization and briefs are built on top. REST, CLI and MCP are thin wrappers over one service layer.

**Tech stack:** Python, uv, FastAPI, Pydantic v2, SQLAlchemy 2.1 async + Alembic, asyncpg, PostgreSQL 19, pgvector, httpx, typer, official `anthropic` and MCP SDKs, OpenTelemetry, pytest, Ruff, mypy strict.

## How to use this plan

- One session = one section under [Session split](#session-split). Work the steps top to bottom and tick each box with the commit SHA.
- The spec is frozen. When this plan and the spec disagree, the spec wins, except for the items listed in [Plan-level resolutions](#plan-level-resolutions).
- Test code below fixes the **contract** (names, inputs, expected behaviour). It has not been executed. Library calls are verified against current docs when the task starts.
- Values that a task exists to measure (models, thresholds, metric results) are never pre-filled here.
- Every task ends with the same gate, called **the quality gate** below:

  ```bash
  uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
  ```

- Commits: conventional, with scope. Branch: `feature/tm-<task number>-<slug>`, one per task, merged to `main` through a PR with green CI.

## Session split

Estimates are focused hours from the spec. Splits inside T3 and T12 are planning splits, not spec numbers.

| Release | Session | Tasks | Estimate |
|---|---|---|---|
| v0.1.0 | [S1](#session-1) | T1 | 5 h |
| v0.1.0 | [S2](#session-2) | T2 | 9 h |
| v0.1.0 | [S3](#session-3) | T3, part A: harness, statistics, CI gate | 6 h |
| v0.1.0 | [S4](#session-4) | T3, part B: golden sets, grading, review | 9 h |
| v0.1.0 | [S5](#session-5) | T4 | 4 h |
| v0.1.0 | [S6](#session-6) | T5 | 9 h |
| v0.1.0 | [S7](#session-7) | T6, T9 → **GATE A** | 4.5 h |
| v0.1.0 | [S8](#session-8) | T7 | 6 h |
| v0.1.0 | [S9](#session-9) | T8, T10 → **GATE v0.1** | 7 h |
| v0.2.0 | [S10](#session-10) | T11; T12, part A: import and context | 7 h |
| v0.2.0 | [S11](#session-11) | T12, part B: generation and validation | 5 h |
| v0.2.0 | [S12](#session-12) | T12, part C: brief evals → **GATE v0.2** | 6 h |
| v0.3.0 | [S13](#session-13) | T13 → **GATE v0.3** | 7 h |
| Private repos | [S14](#session-14) | T14 | 5 h |

v0.1.0 ≈ 60 h, v0.2.0 ≈ 18 h, v0.3.0 ≈ 7 h, T14 ≈ 5 h. Total ≈ 90 h; with the 20% margin ≈ 108 h. Recalibrate after v0.1.0.

```
T1 ─► T2 ─► T3 ─► T4 ─► T5 ─► T6 ─► T9 ─► T7 ─► T8 ─► T10 (v0.1.0)
                                                      └─► T11 ─► T12 (v0.2.0) ─► T13 (v0.3.0)
                                                                      └─► T14 (private repos)
```

## Plan-level resolutions

The spec leaves these gaps. Each has a default so that no session stalls on it.

| # | Gap in the spec | Resolution |
|---|---|---|
| P1 | T3 grades a *pooled* candidate set, but the systems that form the pool arrive in T4 and T5. | T3 pools from a term-overlap ranker plus a manual pass over the page list. T4 and T5 each run a **pool top-up**: pages newly returned in a system's top 5 are graded (P8), blind to which system returned them, before any comparison is read. Top-ups only add labels. Changing an existing label still needs a documented labelling error, as the spec requires. |
| P2 | T3 must commit a baseline, but no retriever exists yet. | T3 commits a baseline for the term-overlap ranker, which proves the gate works. T4 replaces it with the lexical baseline, T6 with the shipped default. Each replacement is justified in its PR. |
| P3 | The benchmark task is chosen in T5 but used from T4. | T3 part A picks the task, checks its licence and starts ADR 0001 with that section. T5 completes the ADR. |
| P4 | T9 can start "any time after T1", but its criterion needs lexical, dense and fusion spans. | T9 runs right after T6. |
| P5 | `unaccent()` is not immutable, so it cannot be used directly in a generated `tsvector` column. | Put `unaccent` inside a custom text search configuration and index with that configuration. |
| P6 | Candidate embedding models have different dimensions. | The comparison table uses an untyped `vector` column with exact search. A fixed-dimension HNSW index is added only for the chosen model, if at all. |
| P7 | The spec names SQLAlchemy 2.0 and `claude-opus-5-5`; newer releases exist. | Decided by Adrian on 2026-12-27: SQLAlchemy 2.1 and `claude-opus-5-6`. T1 updates the version in `CLAUDE.md`. |
| P8 | The spec has all relevance graded by hand on a 0/1/2 scale. | Relevance is graded with **UMBRELA**, the open-source version of Bing's relevance assessor, and validated by Adrian on a blind sample. Its 0–3 scale is used unchanged; a page counts as relevant from grade 2. Details in [Relevance grading protocol](#relevance-grading-protocol). |
| P9 | The spec does not say how a new environment gets its schema, or that the image is tested. | Compose runs migrations in a one-shot `migrate` service, and CI builds the image and checks `/health` through compose. |
| P10 | T3 part A needs a frozen corpus and a baseline for the runner and the gate, but both are created in part B. | Part A gates on a small synthetic corpus in `tests/evals/fixtures/`. Part B commits the real corpus and baseline and removes `--dataset` and `--baseline` from `evals.yml`. |

## File Structure

### NEW files

| Path | Task |
|---|---|
| `pyproject.toml`, `uv.lock`, `.python-version`, `src/topicmesh/{__init__,config,db,models}.py`, `src/topicmesh/api/` | T1 |
| `docker-compose.yml`, `Dockerfile`, `.github/workflows/ci.yml` | T1 |
| `migrations/` | T1, T2, T4, T5, T11, T12 |
| `src/topicmesh/ingest/`, `src/topicmesh/cli.py` | T2 |
| `evals/`, `.github/workflows/evals.yml` | T3 |
| `src/topicmesh/retrieval/lexical.py`, `docs/adr/0002-lexical-search-polish.md` | T4 |
| `src/topicmesh/embeddings/`, `src/topicmesh/retrieval/dense.py` | T5 |
| `docs/adr/0001-embedding-model.md` | started in T3 (P3), completed in T5 |
| `src/topicmesh/retrieval/{fusion,search}.py` | T6 |
| `src/topicmesh/links/` | T7 |
| `src/topicmesh/mcp_server.py` | T8, extended in T12 and T13 |
| `src/topicmesh/observability.py` | T9 |
| `docs/architecture.md` | T10 |
| `src/topicmesh/runs.py` | T11 |
| `src/topicmesh/gsc/`, `src/topicmesh/briefs/` | T12 |
| `src/topicmesh/cannibalization/`, `docs/adr/0003-cannibalization-thresholds.md` | T13 |
| `tests/` mirroring `src/` | every task |

### MODIFIED files

| Path | Task |
|---|---|
| `.gitignore` | T1, T3 |
| `README.md` | T10, T12, T13 |
| `docs/workflow/flow-config.json` | T1 (not listed in the spec; adds preflight checks) |
| `src/topicmesh/{config,models,cli}.py`, `src/topicmesh/api/` | later tasks add settings, tables, commands and routes |
| Consumer repositories (private) | T14 |

The extraction-library ADR (T2) has no path in the spec. It takes the next free number, `docs/adr/0004-content-extraction.md`.

### Boundaries

- API routes, CLI commands and MCP handlers contain no business logic. They call the service layer.
- Only `config.py` reads the environment.
- Only `retrieval/` contains ranking SQL. `links/`, `briefs/` and `cannibalization/` call it.
- Only `briefs/generate.py` and the brief judge call Claude, always through `runs.py`. The one exception is the offline relevance grader in `evals/judge.py` (T3), which prints and records its own cost.
- `evals/` imports `topicmesh`. `topicmesh` never imports `evals`.
- Competitor text, Search Console metrics and raw exports exist only in the local database and `evals/private/`.

---

# Release v0.1.0 — retrieval, evals, links, MCP

### Session 1

## Task 1: Project skeleton and infrastructure

**Status:** DONE 2026-12-28 (PR #2, commit `e734490`; quality and compose jobs green) · **Estimate:** 5 h · **Depends on:** — · **Branch:** `feature/tm-001-skeleton`

A running API, a real PostgreSQL 19 with pgvector, migrations and CI. Everything later is tested against this database, so the image is checked before any model is written.

**Files:**
- Create: `pyproject.toml`, `uv.lock`, `.python-version`, `docker-compose.yml`, `Dockerfile`, `.github/workflows/ci.yml`
- Create: `src/topicmesh/{__init__,config,db,models}.py`, `src/topicmesh/api/{__init__,app}.py`
- Create: `alembic.ini`, `migrations/env.py`, `migrations/versions/0001_extensions.py`
- Modify: `.gitignore`, `CLAUDE.md` (SQLAlchemy 2.1), `docs/workflow/flow-config.json`
- Test: `tests/conftest.py`, `tests/test_database.py`, `tests/api/test_health.py`

**Acceptance criteria:**
- `docker compose up` starts PostgreSQL 19 with pgvector and the API; `/health` returns 200
- `alembic upgrade head` on an empty DB succeeds; `vector` and `unaccent` extensions present; `polish` text search configuration available
- CI green: Ruff, mypy strict, pytest against real Postgres

**Prerequisites (checked 2026-12-28):** `uv` 0.14.0 and Docker Desktop (engine 29.10.2) are installed. A local PostgreSQL 16 listens on 5432, so compose publishes port **5433**. Python 3.15.3 is the current stable release, and the planned dependencies, including torch and sentence-transformers, resolve to 3.15 wheels.

The image check in Step 2 was run on `pgvector/pgvector:1.0.0-pg19` in a temporary container and passed: PostgreSQL 19.0, `vector` 1.0.0, `unaccent` 1.1, `polish` configuration, dictionary `polish_stem`, data under `/var/lib/postgresql/19/docker`.

**Local workflow:** application code and tests run natively through `uv` for a fast loop, against the database container. The full container stack is what CI checks and what gets deployed.

- [x] **Step 1 — Tooling.** (DONE 2026-12-28 — PR #2, commit `e734490`. uv 0.14.0, Python 3.15.3.) Confirm that `uv --version` and `docker info` succeed. Pin Python 3.15 in `.python-version`. Create the project with a `src/` layout, runtime dependencies (fastapi, uvicorn, pydantic-settings, sqlalchemy[asyncio] 2.1.x, asyncpg, alembic, pgvector, structlog) and dev dependencies (ruff, mypy, pytest, pytest-asyncio, httpx). Set `strict = true` for mypy and `asyncio_mode = "auto"` for pytest.

- [x] **Step 2 — Database image check (STOP gate).** (DONE 2026-12-28 — PR #2, commit `e734490`. All three listed; PostgreSQL 19.0, `vector` 1.0.0.)

  ```yaml
  # docker-compose.yml
  services:
    db:
      image: pgvector/pgvector:1.0.0-pg19
      environment:
        POSTGRES_USER: topicmesh
        POSTGRES_PASSWORD: topicmesh
        POSTGRES_DB: topicmesh
      ports: ["127.0.0.1:5433:5432"]
      volumes: ["pgdata:/var/lib/postgresql"]
      healthcheck:
        test: ["CMD-SHELL", "pg_isready -U topicmesh"]
        interval: 2s
        retries: 30
    api:
      build: .
      environment:
        DATABASE_URL: postgresql+asyncpg://topicmesh:topicmesh@db:5432/topicmesh
      ports: ["127.0.0.1:8000:8000"]
      depends_on:
        migrate: { condition: service_completed_successfully }
    migrate:
      build: .
      command: ["alembic", "upgrade", "head"]
      environment:
        DATABASE_URL: postgresql+asyncpg://topicmesh:topicmesh@db:5432/topicmesh
      depends_on:
        db: { condition: service_healthy }
  volumes:
    pgdata:
  ```

  ```bash
  docker compose up -d --wait db
  docker compose exec db psql -U topicmesh -c "select cfgname from pg_ts_config where cfgname='polish'" \
    -c "select name from pg_available_extensions where name in ('vector','unaccent')"
  ```

  Expected: `polish`, `vector` and `unaccent` are all listed. If one is missing, fix the image before continuing.

- [x] **Step 3 — Failing tests.** (DONE 2026-12-28 — PR #2, commit `e734490`. Tests written first.)

  ```python
  # tests/test_database.py
  from sqlalchemy import text
  from sqlalchemy.ext.asyncio import AsyncSession


  async def test_required_extensions_are_installed(session: AsyncSession) -> None:
      rows = await session.scalars(text("select extname from pg_extension"))
      assert {"vector", "unaccent"} <= set(rows)


  async def test_polish_stemmer_reduces_inflected_forms(session: AsyncSession) -> None:
      row = await session.scalar(
          text("select to_tsvector('polish', 'remonty') @@ to_tsquery('polish', 'remont')")
      )
      assert row is True
  ```

  ```python
  # tests/api/test_health.py
  from httpx import ASGITransport, AsyncClient

  from topicmesh.api.app import create_app


  async def test_health_returns_ok() -> None:
      async with AsyncClient(transport=ASGITransport(create_app()), base_url="http://test") as client:
          response = await client.get("/health")
      assert response.status_code == 200
      assert response.json() == {"status": "ok"}
  ```

  `tests/conftest.py` reads `TEST_DATABASE_URL` (default: database `topicmesh_test` on port 5433), creates that database if missing, runs `alembic upgrade head` once per test run, and gives each test a `session` that is rolled back. It refuses to run when the database name does not end in `_test`.

- [x] **Step 4 — Verify failure.** (DONE 2026-12-28 — PR #2, commit `e734490`. Failed on the missing `topicmesh.api.app` and the missing Alembic config.) `uv run pytest` → fails on the missing `topicmesh.api.app` and missing migrations.

- [x] **Step 5 — Implement.** (DONE 2026-12-28 — PR #2, commit `e734490`. Default URLs use `127.0.0.1` instead of `localhost`; `api` got a healthcheck; allowlist `.dockerignore` added.)

  ```python
  # src/topicmesh/config.py
  from functools import lru_cache

  from pydantic import SecretStr
  from pydantic_settings import BaseSettings, SettingsConfigDict


  class Settings(BaseSettings):
      model_config = SettingsConfigDict(env_file=".env", extra="ignore")

      database_url: str = "postgresql+asyncpg://topicmesh:topicmesh@localhost:5433/topicmesh"
      anthropic_api_key: SecretStr | None = None


  @lru_cache
  def get_settings() -> Settings:
      return Settings()
  ```

  ```python
  # src/topicmesh/api/app.py
  from fastapi import FastAPI


  def create_app() -> FastAPI:
      app = FastAPI(title="topicmesh")

      @app.get("/health")
      async def health() -> dict[str, str]:
          return {"status": "ok"}

      return app
  ```

  Migration 0001 runs `CREATE EXTENSION IF NOT EXISTS` for `vector` and `unaccent`. `db.py` holds the async engine and session factory, `models.py` the declarative base. Configure structured logging in the app factory. The Dockerfile installs with `uv sync --frozen --no-dev` and runs as a non-root user.

- [x] **Step 6 — Verify pass.** (DONE 2026-12-28 — PR #2, commit `e734490`. 3 tests pass; stack starts with `--wait`, `/health` returns 200; migration ran on an empty database.) Run the quality gate, then `docker compose up -d --wait` and `curl -s http://localhost:8000/health` → `{"status":"ok"}`.

- [x] **Step 7 — CI.** (DONE 2026-12-28 — PR #2, commit `e734490`. Both jobs green on PR #2.) `ci.yml` runs on push and PR: a Postgres service container from the same image, `uv sync --frozen`, then the four quality-gate commands. A second job builds the image, runs `docker compose up -d --wait` from a clean checkout and requests `/health`. Workflow permissions are `contents: read`.

- [x] **Step 8 — Preflight checks.** (DONE 2026-12-28 — PR #2, commit `e734490`. Preflight exits 0 with three passing checks.) Add to `docs/workflow/flow-config.json`, all non-blocking:

  ```json
  "checks": [
    { "name": "ruff", "cmd": "uv run ruff check", "blocking": false },
    { "name": "mypy", "cmd": "uv run mypy", "blocking": false },
    { "name": "pytest", "cmd": "uv run pytest", "blocking": false, "timeout": 180 }
  ]
  ```

  Run `bash docs/workflow/preflight.sh` → exit 0 with three passing checks.

- [x] **Step 9 — Commit.** (DONE 2026-12-28 — PR #2, commit `e734490`. One commit.) Stage only the files listed above. `feat(core): add project skeleton with Postgres 19, migrations and CI`

### Session 2

## Task 2: Ingest pipeline

**Status:** DONE 2026-12-28 (PR #3, commits `8b984ca`, `ea493f3`, `91e6b2b`, `f7ef1e2`; quality and compose jobs green; merged as `2c4e3ff`) · **Estimate:** 9 h · **Depends on:** T1 · **Branch:** `feature/tm-002-ingest`

Turns a sitemap into documents and heading-based chunks with indexability metadata and in-body links. Boilerplate flags and link context come from here, so extraction errors surface later as bad suggestions.

**Files:**
- Create: `src/topicmesh/ingest/{__init__,sitemap,fetch,extract,chunk,service}.py`, `src/topicmesh/cli.py`, `src/topicmesh/api/sites.py`
- Create: `migrations/versions/0002_sites_documents_chunks_links.py`, `docs/adr/0004-content-extraction.md`
- Modify: `src/topicmesh/{config,models}.py`, `src/topicmesh/api/app.py`
- Test: `tests/ingest/`, `tests/fixtures/site/` (small synthetic HTML site)

**Acceptance criteria:**
- Ingesting a fixture site twice creates no duplicate documents or chunks; the second run marks zero chunks as changed
- `robots.txt` disallow respected (test with a fixture)
- Chunks carry heading path; nav, footer and repeated CTA chunks are flagged as boilerplate on fixture pages
- `canonical` and `meta robots` stored per document

- [x] **Step 1 — Schema.** (DONE 2026-12-28 — PR #3, commit `8b984ca`. Also stores the raw `meta_robots`. Upgrade, downgrade and `alembic check` pass.) Tables: `sites` (root URL, role `own`/`competitor`), `documents` (URL, final URL, status, title, meta description, canonical, indexable flag, content hash, fetched-at; unique on site + URL), `chunks` (document, ordinal, heading path, text, token count, content hash, boilerplate flag), `links` (source document, target URL, anchor, paragraph, in-body flag). Commit: `feat(ingest): add site, document, chunk and link tables`

- [x] **Step 2 — Extraction ADR.** (DONE 2026-12-28 — PR #3, commit `ea493f3`. Semantic selectors chosen over trafilatura; compared on 41 pages of two own sites.) Compare a main-content extractor with targeted selectors on a few real pages of each own site. Score three things: body text kept, navigation and CTA removed, links kept with their paragraph. Record the choice in ADR 0004. Commit: `docs(adr): record content extraction choice`

- [x] **Step 3 — Failing tests.** (DONE 2026-12-28 — PR #3, commit `91e6b2b`. `ingest_site` takes a registered site and settings; the tests wrap it to keep the call shown here.)

  ```python
  # tests/ingest/test_chunk.py
  from topicmesh.ingest.chunk import Section, chunk_sections


  def count_words(text: str) -> int:
      return len(text.split())


  def test_chunk_never_crosses_a_long_section_boundary() -> None:
      sections = [Section(("A",), "a " * 80), Section(("B",), "b " * 80)]
      chunks = chunk_sections(sections, count_tokens=count_words, max_tokens=100, min_tokens=20, overlap=0)
      assert [c.heading_path for c in chunks] == [("A",), ("B",)]


  def test_short_sibling_sections_are_merged_under_their_parent() -> None:
      sections = [Section(("FAQ", "Q1"), "a " * 5), Section(("FAQ", "Q2"), "b " * 5)]
      chunks = chunk_sections(sections, count_tokens=count_words, max_tokens=100, min_tokens=20, overlap=0)
      assert [c.heading_path for c in chunks] == [("FAQ",)]


  def test_no_chunk_exceeds_the_cap() -> None:
      sections = [Section(("A",), "a " * 450)]
      chunks = chunk_sections(sections, count_tokens=count_words, max_tokens=100, min_tokens=20, overlap=10)
      assert all(count_words(c.text) <= 100 for c in chunks)
  ```

  ```python
  # tests/ingest/test_service.py
  async def test_second_ingest_changes_nothing(session, fixture_site) -> None:
      await ingest_site(session, fixture_site)
      second = await ingest_site(session, fixture_site)
      assert (second.documents_created, second.chunks_changed) == (0, 0)


  async def test_disallowed_url_is_never_requested(session, fixture_site) -> None:
      await ingest_site(session, fixture_site)
      assert "/private/" not in fixture_site.requested_paths


  async def test_chunk_repeated_on_three_pages_is_boilerplate(session, fixture_site) -> None:
      await ingest_site(session, fixture_site)
      assert await boilerplate_texts(session) == {fixture_site.cta_text}
  ```

  Serve the fixture site through an httpx mock transport. Also test sitemap index files, a missing sitemap, redirects, a 404, a removed chunk, and `noindex` plus canonical storage.

- [x] **Step 4 — Verify failure.** (DONE 2026-12-28 — PR #3, commit `91e6b2b`. Failed on the missing `topicmesh.ingest` module.) `uv run pytest tests/ingest` → import errors.

- [x] **Step 5 — Implement.** (DONE 2026-12-28 — PR #3, commit `91e6b2b`. Repeated sections are detected before chunking and never merged. `f7ef1e2` rejects sitemaps that declare a DTD.) Discovery and `robots.txt`, bounded async fetching with a rate limit and a fixed generic User-Agent, extraction, chunking, hashing, boilerplate flagging as a site-wide pass after all pages are stored. The token counter is injected because the embedding model is not chosen until T5; until then use one documented default tokenizer.

- [x] **Step 6 — Entry points.** (DONE 2026-12-28 — PR #3, commit `91e6b2b`. Both were run against the local database.) `topicmesh ingest <site> --role own|competitor` and `POST /sites/{id}/ingest`, both calling `ingest.service`.

- [x] **Step 7 — Verify on real pages.** (DONE 2026-12-28 — PR #3, commit `91e6b2b`. Two own sites, 16 and 25 pages: 119 and 245 chunks, zero changed on repeated runs; 14 random chunks read by eye.) Ingest one own site twice. Check ten chunks by eye for navigation leakage and cut headings. The second run must report zero changed chunks.

- [x] **Step 8 — Quality gate and commit.** (DONE 2026-12-28 — PR #3, commit `91e6b2b`. 38 tests pass at `f7ef1e2`; Ruff and mypy are clean.) `feat(ingest): add idempotent sitemap ingest with heading-based chunks`

### Session 3

## Task 3: Eval harness and golden sets

**Status:** WIP — part A done 2026-12-28 (PR #5), part B TODO · **Estimate:** 15 h (part A ≈ 6 h, part B ≈ 9 h) · **Depends on:** T2 · **Branches:** `feature/tm-003-eval-harness`, `feature/tm-003-golden-sets`

The measuring instrument for every later decision. Built before the retrievers so the labels cannot be shaped by a preferred system.

**Files:**
- Create: `evals/{__init__,run,harness,metrics,stats,judge}.py`, `evals/prompts/umbrela.yaml` (with its Apache-2.0 notice), `evals/datasets/`, `evals/baselines/retrieval.json`, `.github/workflows/evals.yml`
- Create: `docs/adr/0001-embedding-model.md` (benchmark and licence section only)
- Modify: `.gitignore` (`evals/private/`, benchmark downloads, eval outputs)
- Test: `tests/evals/`

**Acceptance criteria:**
- Golden sets stored as JSONL with provenance; ≥ 60 graded queries, ≥ 15 per stratum
- Link holdout built with masked queries; unmasked condition available as upper bound
- Every metric printed with N and 95% bootstrap CI; paired randomization test implemented and tested
- Baseline JSON committed; CI fails on an injected regression (tested); CI makes no paid API calls
- No private Search Console metrics and no competitor text in the repo (checked by review)
- Independent subagent review and human spot check of the golden sets done

### Part A — harness (S3)

- [x] **Step 1 — Ignore private data first.** (DONE 2026-12-28 — PR #5, commit `2ff8254`. `evals/private/` was already ignored since `e734490`; benchmark downloads and eval outputs added.) Add `evals/private/` to `.gitignore` and confirm with `git check-ignore evals/private/x` before any export touches the disk. Commit: `chore(evals): ignore private eval data`

- [x] **Step 2 — Failing tests.** (DONE 2026-12-28 — PR #5, commit `f655e40`. Tests written first; they failed on the missing modules.)

  ```python
  # tests/evals/test_metrics.py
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


  def test_mrr_uses_first_relevant_rank() -> None:
      assert mrr_at_k(["x", "b", "a"], GRADES, k=10) == 0.5


  def test_ndcg_is_one_for_ideal_order_and_lower_when_swapped() -> None:
      assert ndcg_at_k(["a", "b"], GRADES, k=5) == pytest.approx(1.0)
      assert ndcg_at_k(["b", "a"], GRADES, k=5) < 1.0
  ```

  ```python
  # tests/evals/test_stats.py
  from evals.stats import bootstrap_ci, paired_randomization_p


  def test_bootstrap_ci_is_reproducible_and_contains_the_mean() -> None:
      scores = [0.0, 1.0] * 30
      low, high = bootstrap_ci(scores, seed=7)
      assert (low, high) == bootstrap_ci(scores, seed=7)
      assert low < 0.5 < high


  def test_identical_systems_are_not_a_win() -> None:
      scores = [0.0, 1.0] * 30
      assert paired_randomization_p(scores, scores, seed=7) == 1.0


  def test_consistent_improvement_is_significant() -> None:
      assert paired_randomization_p([1.0] * 30, [0.0] * 30, seed=7) < 0.05
  ```

  ```python
  # tests/evals/test_gate.py
  from evals.harness import check_regression


  def test_gate_tolerates_one_query_and_fails_beyond_it() -> None:
      baseline = {"recall@5": 0.80}
      assert check_regression(baseline, {"recall@5": 0.79}, n_queries=60) == []
      assert check_regression(baseline, {"recall@5": 0.75}, n_queries=60) == ["recall@5"]
  ```

- [x] **Step 3 — Verify failure, implement, verify pass.** (DONE 2026-12-28 — PR #5, commit `f655e40`. Queries without a relevant page are left out of every metric, not only recall, so all metrics share one N; the report lists them.) `uv run pytest tests/evals`. Decide and document how recall treats a query with no relevant page: such queries are excluded from recall and listed in the report.

- [x] **Step 4 — Runner.** (DONE 2026-12-28 — PR #5, commit `f655e40`. Runs on the synthetic corpus from P10; the baseline comparison prints the per-query diff.) `uv run python -m evals.run --suite retrieval` loads the frozen corpus into the test database, runs a system, and prints each metric per stratum with N, the CI and the per-query diff. Include the term-overlap ranker (P1, P2).

- [x] **Step 5 — CI gate.** (DONE 2026-12-28 — PR #5, commit `f655e40`. PR #4 reversed every ranking and its [Evals run](https://github.com/codejasz/topicmesh/actions/runs/52402105759) failed; PR #4 is closed.) `evals.yml` runs the retrieval suite on PRs with no API secrets in its environment. Prove the gate: push a commit that reverses the ranking on a throwaway branch, confirm that CI fails, and link the failed run in the PR.

- [x] **Step 6 — Public benchmark (P3).** (DONE 2026-12-28 — PR #5, commit `0171410`. SciFact-PL. The Polish corpus states no licence; Adrian accepted the gap on 2026-12-28, recorded in `9030c7e`.) Choose one small PIRB / BEIR-PL task. Read its licence at the source, and record the licence, URL and date in ADR 0001. Add an on-demand loader that downloads to an ignored directory. If no licence permits the use, stop and report it.

- [x] **Step 7 — Quality gate and commit.** (DONE 2026-12-28 — PR #5, commit `f655e40`. Review found one bug, fixed in `72b7f9b`; 62 tests pass.) `feat(evals): add retrieval harness with confidence intervals and CI gate`

### Session 4

### Part B — golden sets (S4)

#### Relevance grading protocol

UMBRELA ([paper](https://arxiv.org/abs/2406.06519), [code](https://github.com/castorini/umbrela), Apache-2.0) was used for automatic judging in the TREC 2024 RAG track. What the literature supports, and what it does not:

- UMBRELA's published agreement with human assessors on TREC data is κ 0.31–0.37 on four grades and 0.42–0.50 on relevant / not relevant. System rankings still correlated at τ 0.87–0.94.
- The ranking is less reliable among the best systems, which is the comparison T4–T6 make: [Clarke & Dietz](https://arxiv.org/abs/2412.17156) report τ = 0.51 for the top 20 runs.
- Automatic judgments become circular when the judge's model is also part of a ranked system.
- No published Polish agreement figure was found. The human sample below supplies one.

Rules:

1. **Prompt:** `qrel_zeroshot_bing.yaml` from commit `e2c4e4126bf7b568d9230008b465a58445cabc30`, wording unchanged. "Passage" is the extracted page text. This is an adaptation, because the original grades short passages.
2. **Judge:** `claude-opus-5-6`. The published figures are for GPT-4o, so they do not transfer. No sampling parameters are sent, because the model does not accept them; reproducibility comes from committing the labels with model id, prompt commit and date.
3. **Human sample:** Adrian grades the whole pool of 15 randomly drawn queries, 5 per stratum, before seeing any judge output. Whole queries, not loose pairs, so that metrics can be computed from human labels alone. Human grades replace the judge's on these queries.
4. **Agreement:** report κ (four grades and binary) with N and a CI, and the direction of disagreements. Binary κ below 0.4 means the judge is not usable as is: inspect the errors, change the setup, and validate on newly drawn queries.
5. **Use in decisions:** a system comparison counts as a win only if its direction also holds on the human-graded queries.
6. **No Claude-based ranker** may be evaluated on these labels.
7. **Wording:** every report says "graded by an LLM (UMBRELA prompt), validated by a human on N pairs", never "hand-graded".

- [ ] **Step 1 — Freeze the corpus.** Export extracted text of the two own sites with source URL and fetch date. Before the consented site's text is committed, Adrian confirms that the written consent is on record.
- [ ] **Step 2 — Queries.** Write three strata, ≥ 15 each and ≥ 60 in total: (a) Search Console queries, (b) inflected and diacritic-free variants, (c) paraphrase and intent queries written without seeing page titles. Row format:

  ```json
  {"id": "q001", "query": "...", "stratum": "gsc|inflection|paraphrase", "site": "...", "grades": {"/path/": {"grade": 2, "graded_by": "human|umbrela"}}, "provenance": "...", "graded_at": "YYYY-MM-DD"}
  ```

  Search Console query texts are committed only for properties whose owner agreed, after manual review, without metrics.
- [ ] **Step 3 — Grade** per the protocol, over the pool from P1. Order: draw the sample, Adrian grades it with candidates shuffled and the source ranker hidden, then estimate the judge's cost and get approval, then run `evals/judge.py`. Test the score parser, including a reply without a valid score, which must fail loudly.
- [ ] **Step 4 — Link holdout.** Build in-body links from the `links` table, excluding navigation, CTA and listing targets. Test that the masked query does not contain the anchor text and that the hidden link is absent from the evaluation link graph.
- [ ] **Step 5 — Dataset validation test.** Assert schema, unique ids, stratum sizes, that every graded path exists in the corpus, and that no row has click, impression or position fields.
- [ ] **Step 6 — Review.** A fresh subagent sees only the data and the claims. Then a human spot check. Record both in the PR.
- [ ] **Step 7 — Baseline and commit.** Commit `evals/baselines/retrieval.json` and point `evals.yml` at it (P10). `test(evals): add graded Polish golden set and link holdout`

A stratum below 15 queries is reported as underpowered, not merged.

### Session 5

## Task 4: Lexical retrieval — Polish full-text search

**Status:** TODO · **Estimate:** 4 h · **Depends on:** T3 · **Branch:** `feature/tm-004-lexical`

The baseline every dense result must beat. A weak baseline here would make embeddings look better than they are.

**Files:**
- Create: `src/topicmesh/retrieval/{__init__,lexical}.py`, `migrations/versions/0003_text_search.py`, `docs/adr/0002-lexical-search-polish.md`
- Modify: `src/topicmesh/{config,models}.py`, `evals/baselines/retrieval.json`
- Test: `tests/retrieval/test_lexical.py`

**Acceptance criteria:**
- ADR 0002 compares configurations (a)–(c) — and (d) if triggered — per stratum with CIs
- ADR 0002 lists stemmer failure modes with examples from the fixture corpus
- OR-query construction for paragraph inputs covered by tests

- [ ] **Step 1 — Failing tests.**

  ```python
  # tests/retrieval/test_lexical.py
  async def test_paragraph_query_matches_on_any_term(session, corpus) -> None:
      paragraph = "Zanim zamówisz ekipę, sprawdź wycenę remontu łazienki i harmonogram prac."
      hits = await lexical_search(session, paragraph, k=5)
      assert corpus.bathroom_page in {h.document_url for h in hits}


  async def test_query_operators_in_user_text_are_harmless(session, corpus) -> None:
      await lexical_search(session, "remont & | ! ( ) : * '", k=5)


  async def test_query_without_lexemes_returns_nothing(session, corpus) -> None:
      assert await lexical_search(session, "?!", k=5) == []


  async def test_boilerplate_and_other_roles_are_excluded(session, corpus) -> None:
      hits = await lexical_search(session, corpus.cta_text, k=10, role="own")
      assert all(not h.is_boilerplate and h.role == "own" for h in hits)
  ```

- [ ] **Step 2 — Verify failure.** `uv run pytest tests/retrieval` → import error.
- [ ] **Step 3 — Implement.** Create the custom configurations from P5 in the migration, on top of the `polish_stem` dictionary. First observations from the T1 image check, to be confirmed on the corpus: `remont`, `remonty` and `remontu` share a stem; `łazienka` and `łazience` do not (`łazienk` / `łazienc`); without `unaccent`, `lazienki` does not match `łazienki`. Build OR queries from lexemes produced by Postgres, not by string-joining user input. Rank with `ts_rank_cd`, with a stable tie-break on chunk id.
- [ ] **Step 4 — Measure.** Pool top-up (P1), then run (a), (b) and (c) on the golden set per stratum and on the benchmark. Compare AND with OR on short queries. Trigger (d) only if (b) and (c) lose measurably on the inflection stratum. If the best configuration loses to `simple` + `unaccent`, check tokenization and `unaccent` order first.
- [ ] **Step 5 — ADR 0002 and baseline.** Numbers with N and CIs, failure modes with corpus examples, the chosen configuration. Replace the baseline and justify it in the PR.
- [ ] **Step 6 — Quality gate and commit.** `feat(retrieval): add Polish full-text search with measured configuration`

### Session 6

## Task 5: Embedding providers and dense retrieval spike

**Status:** TODO · **Estimate:** 9 h · **Depends on:** T4 · **Branch:** `feature/tm-005-dense`

Answers the project's empirical question: does dense retrieval add value over a Polish stemmer on small sites? "No" is an acceptable result.

**Files:**
- Create: `src/topicmesh/embeddings/{__init__,base}.py`, `src/topicmesh/embeddings/providers/`, `src/topicmesh/retrieval/dense.py`, `migrations/versions/0004_embeddings.py`
- Modify: `docs/adr/0001-embedding-model.md`, `src/topicmesh/{config,models}.py`, `src/topicmesh/ingest/service.py`, `.github/workflows/evals.yml`
- Test: `tests/embeddings/`, `tests/retrieval/test_dense.py`

**Acceptance criteria:**
- ≥ 2 providers implemented behind the protocol, switchable by config
- ADR 0001 contains recall / MRR / nDCG with CIs on the domain golden set and the public benchmark task, plus throughput, memory and cost for each candidate
- Licence of the benchmark task recorded in ADR 0001
- Result against the best lexical configuration reported as measured

- [ ] **Step 1 — Verify candidates.** From model cards and vendor docs, dated in ADR 0001: 2–3 candidates with at least one Polish-specific open-weight model, their licence, dimension, token limit, required query and document prefixes, and price. Confirm with Adrian before any paid API call.
- [ ] **Step 2 — Failing tests.**

  ```python
  # src/topicmesh/embeddings/base.py — contract
  class Embedder(Protocol):
      @property
      def model_id(self) -> str: ...
      @property
      def dimension(self) -> int: ...
      async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...
      async def embed_query(self, text: str) -> list[float]: ...
  ```

  ```python
  # tests/retrieval/test_dense.py — uses a deterministic FakeEmbedder
  async def test_nearest_chunk_ranks_first(session, corpus, fake_embedder) -> None:
      hits = await dense_search(session, fake_embedder, corpus.known_text, k=3)
      assert hits[0].text == corpus.known_text


  async def test_vectors_of_other_models_are_ignored(session, corpus, fake_embedder, other_embedder) -> None:
      await embed_missing(session, other_embedder)
      assert await dense_search(session, fake_embedder, corpus.known_text, k=3) == []


  async def test_reingest_embeds_only_changed_chunks(session, corpus, fake_embedder) -> None:
      await embed_missing(session, fake_embedder)
      assert await embed_missing(session, fake_embedder) == 0
  ```

- [ ] **Step 3 — Verify failure, implement, verify pass.** `embeddings` is keyed by `(chunk_id, model_id)` with an untyped `vector` column (P6). Search is exact cosine distance. Local-model dependencies go in an optional extra, so a plain install stays small.
- [ ] **Step 4 — Eval cache.** Cache vectors by (content hash, model id), for queries too. Commit the default model's fixture vectors or restore them from the Actions cache. A cache miss in CI fails the run instead of calling an API.
- [ ] **Step 5 — Measure.** Pool top-up (P1), then each candidate × both input variants (chunk text; "title › heading path › text") on the golden set and the benchmark. Record throughput, peak memory and cost per 1k chunks. Memory is measured on the target VPS, or marked as measured elsewhere.
- [ ] **Step 6 — Decide.** Quality first, then memory and operability. Complete ADR 0001, including the paired test against the best lexical configuration. If the chosen model's tokenizer differs from T2's default, switch the token counter and re-run T4's numbers.
- [ ] **Step 7 — Quality gate and commit.** `feat(embeddings): add providers and dense retrieval with measured default`

### Session 7

## Task 6: Hybrid fusion and search API

**Status:** TODO · **Estimate:** 3 h · **Depends on:** T5 · **Branch:** `feature/tm-006-hybrid-search`

Combines both retrievers and exposes search to every interface. Ships hybrid only if it wins.

**Files:**
- Create: `src/topicmesh/retrieval/{fusion,search}.py`, `src/topicmesh/api/search.py`
- Modify: `src/topicmesh/{cli,config}.py`, `src/topicmesh/api/app.py`, `evals/baselines/retrieval.json`
- Test: `tests/retrieval/{test_fusion,test_search}.py`, `tests/api/test_search.py`

**Acceptance criteria:**
- Hybrid reported against both single retrievers with a paired test; the shipped default is the best measured
- `/search` exposes per-retriever scores and ranks
- p95 search latency recorded on the public benchmark corpus

- [ ] **Step 1 — Failing tests.**

  ```python
  # tests/retrieval/test_fusion.py
  import pytest

  from topicmesh.retrieval.fusion import reciprocal_rank_fusion


  def test_item_found_by_both_retrievers_wins() -> None:
      fused = reciprocal_rank_fusion([[1, 2], [3, 2]], k=60)
      assert fused[0] == (2, pytest.approx(2 / 62))


  def test_ties_are_ordered_by_id() -> None:
      assert [i for i, _ in reciprocal_rank_fusion([[9], [4]], k=60)] == [4, 9]


  def test_one_empty_list_keeps_the_other_order() -> None:
      assert [i for i, _ in reciprocal_rank_fusion([[5, 6], []], k=60)] == [5, 6]
  ```

  API test: each result has URL, heading path, chunk id, fused score, and lexical and dense score and rank (`null` when a retriever did not return it).

- [ ] **Step 2 — Verify failure, then implement.**

  ```python
  def reciprocal_rank_fusion(rankings: Sequence[Sequence[int]], k: int = 60) -> list[tuple[int, float]]:
      scores: dict[int, float] = defaultdict(float)
      for ranking in rankings:
          for rank, item in enumerate(ranking, start=1):
              scores[item] += 1 / (k + rank)
      return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))
  ```

  Run the retrievers concurrently on separate sessions; one `AsyncSession` cannot run two queries at once. The mode (`lexical`, `dense`, `hybrid`) is a config value.

- [ ] **Step 3 — Measure and choose.** Paired test of hybrid against each single retriever. If hybrid does not beat the better one, ship the better one and record why in ADR 0001. Record p95 latency with corpus size and hardware.
- [ ] **Step 4 — Baseline, quality gate, commit.** `feat(retrieval): add search API with measured default retriever`

## Task 9: Tracing (OpenTelemetry)

**Status:** TODO · **Estimate:** 1.5 h · **Depends on:** T6 (P4) · **Branch:** `feature/tm-009-tracing`

Makes each request inspectable without sending page content off the machine.

**Files:**
- Create: `src/topicmesh/observability.py`
- Modify: `src/topicmesh/{config,cli}.py`, `src/topicmesh/api/app.py`, `src/topicmesh/{ingest,embeddings,retrieval}/`
- Test: `tests/test_observability.py`

**Acceptance criteria:**
- One search request produces a trace with lexical, dense and fusion spans
- Spans contain no chunk text (test)

- [ ] **Step 1 — Failing tests** with an in-memory span exporter:

  ```python
  async def test_search_trace_has_all_stages(spans, search_hybrid) -> None:
      await search_hybrid("remont łazienki")
      assert {"retrieval.lexical", "retrieval.dense", "retrieval.fusion"} <= {s.name for s in spans()}


  async def test_spans_never_contain_query_or_chunk_text(spans, search_hybrid, corpus) -> None:
      await search_hybrid(corpus.known_text)
      assert all(corpus.known_text not in s.to_json() for s in spans())
  ```

- [ ] **Step 2 — Verify failure, implement, verify pass.** Spans carry ids, counts and timings. Without an OTLP endpoint nothing leaves the process.
- [ ] **Step 3 — Backend decision.** Try Langfuse first; choose cloud or self-hosted from measured VPS headroom. Record it in `docs/adr/0005-tracing-backend.md`. Creating an account is Adrian's step.
- [ ] **Step 4 — Quality gate and commit.** `feat(observability): add OpenTelemetry spans for ingest and retrieval`

### GATE A

- [ ] ADR 0001 and ADR 0002 hold per-stratum numbers with CIs
- [ ] The shipped retrieval default is the best measured
- [ ] The retrieval baseline is committed
- [ ] The CI gate fails on an injected regression, re-proven against the current baseline

### Session 8

## Task 7: Internal link suggestions

**Status:** TODO · **Estimate:** 6 h · **Depends on:** T6 · **Branch:** `feature/tm-007-links`

Suggests where to add a link, down to the passage, without an LLM.

**Files:**
- Create: `src/topicmesh/links/{__init__,suggest}.py`, `src/topicmesh/api/links.py`, `evals/baselines/links.json`
- Modify: `src/topicmesh/cli.py`, `src/topicmesh/api/app.py`, `evals/run.py`, `.github/workflows/evals.yml`
- Test: `tests/links/test_suggest.py`, `tests/api/test_links.py`

**Acceptance criteria:**
- Masked link-holdout recall@5 reported with CI against the lexical OR and popularity baselines; unmasked reported as upper bound
- Precision@5 on 30 hand-rated suggestions recorded
- No suggestion targets self, an already-linked page, a boilerplate chunk or a non-indexable page (property test)

- [ ] **Step 1 — Failing property test** over every page of the fixture corpus:

  ```python
  async def test_invalid_targets_are_never_suggested(session, corpus) -> None:
      for page in corpus.own_pages:
          for s in await suggest_links(session, page.id, k=10):
              target = corpus.page(s.target_url)
              assert target.id != page.id
              assert target.indexable
              assert s.target_url not in page.outgoing_links
              assert not s.target_chunk_is_boilerplate
  ```

  Add cases for trailing slashes, fragments, redirects and canonicalized-away targets, because each can hide an existing link.

- [ ] **Step 2 — Verify failure, implement, verify pass.** Each suggestion holds target URL, source passage, target heading and score. Default minimum score comes from the holdout, not from a guess.
- [ ] **Step 3 — Measure.** Masked recall@5 against the lexical OR and popularity baselines with a paired test; unmasked as the upper bound.
- [ ] **Step 4 — Hand rating.** Adrian rates 30 top-5 suggestions for pages without in-body links as useful or not. Record precision@5 with N and a CI.
- [ ] **Step 5 — CI, quality gate, commit.** Add the links suite to `evals.yml`. `feat(links): add internal link suggestions with holdout evaluation`

If boilerplate dominates the suggestions, fix component 2, not the ranking.

### Session 9

## Task 8: MCP server

**Status:** TODO · **Estimate:** 4 h · **Depends on:** T7 · **Branch:** `feature/tm-008-mcp`

Exposes search and link suggestions to Claude Code over stdio.

**Files:**
- Create: `src/topicmesh/mcp_server.py`, `docs/mcp.md`
- Modify: `pyproject.toml` (entry point `topicmesh-mcp`)
- Test: `tests/test_mcp_server.py`

**Acceptance criteria:**
- Integration test lists the tools of the current release and calls each successfully against the fixture DB
- Works from Claude Code with a documented config snippet

- [ ] **Step 1 — Check the SDK.** Read the current docs of the official Python SDK (2.4.1 on PyPI on 2026-12-27) for server and stdio client APIs.
- [ ] **Step 2 — Failing integration test.** Spawn `topicmesh-mcp` as a subprocess with an MCP client. Assert that the tool set equals `{"search_site", "suggest_internal_links"}`, call both, and check that results are ranked chunks with URLs. Assert that nothing but protocol messages reaches stdout.
- [ ] **Step 3 — Implement.** Pydantic-validated arguments, no credentials in arguments, logs to stderr. Descriptions state what is returned, limits and when not to call the tool.
- [ ] **Step 4 — Manual check.** Register the server in Claude Code, call both tools on a real site, and document the snippet with placeholder paths.
- [ ] **Step 5 — Quality gate and commit.** `feat(mcp): expose search and link suggestions over stdio`

## Task 10: Showcase documentation and v0.1.0 release

**Status:** TODO · **Estimate:** 3 h · **Depends on:** T8, T9 · **Branch:** `feature/tm-010-release-v0-1`

Makes the results readable by someone who has never seen the project, including what did not work.

**Files:**
- Create: `docs/architecture.md`
- Modify: `README.md`
- Test: `tests/test_readme.py`

**Acceptance criteria:**
- Fresh clone → quickstart works on a public site in under 15 minutes
- README eval table matches the latest committed baseline, with N and CIs
- Tag `v0.1.0` pushed

- [ ] **Step 1 — Failing test.** Parse the README eval table and compare it with `evals/baselines/*.json`, so the table cannot drift.
- [ ] **Step 2 — Write.** README per spec component 10: problem, diagram, eval table with date and corpus size, quickstart, ADR links. Results as measured, no competitor text.
- [ ] **Step 3 — Time the quickstart** from a fresh clone in a new directory and record the time in the PR.
- [ ] **Step 4 — Independent review** of README claims by a subagent that sees only the README, baselines and ADRs.
- [ ] **Step 5 — Quality gate and commit.** `docs(readme): add measured results and quickstart for v0.1.0`
- [ ] **Step 6 — Release.** After merge, tag `v0.1.0` on `main` and set GitHub topics. Ask Adrian before pushing the tag.

### GATE v0.1

- [ ] Masked link-holdout recall@5 reported with CI against both baselines; precision@5 recorded
- [ ] MCP integration test green
- [ ] README table matches the committed baseline
- [ ] Actual hours compared with estimates; v0.2.0 estimates recalibrated

---

# Release v0.2.0 — grounded generation

### Session 10

## Task 11: LLM cost tracking and spend guard

**Status:** TODO · **Estimate:** 3 h · **Depends on:** T10 · **Branch:** `feature/tm-011-cost`

Exists before the first Claude call, so no brief is ever generated without a recorded cost.

**Files:**
- Create: `src/topicmesh/runs.py`, `migrations/versions/0005_runs.py`
- Modify: `src/topicmesh/{config,models}.py`
- Test: `tests/test_runs.py`

**Acceptance criteria:**
- Tokens and cost stored per brief; price table carries source and date
- Spend guard blocks requests when exceeded (tested)

- [ ] **Step 1 — Failing tests.**

  ```python
  def test_cost_uses_decimal_prices_per_million_tokens() -> None:
      price = ModelPrice(input=Decimal("2"), output=Decimal("10"), source="https://example.com", as_of=date(2026, 1, 1))
      assert compute_cost(Usage(input_tokens=500_000, output_tokens=100_000), price) == Decimal("2")


  async def test_guard_refuses_when_monthly_limit_is_reached(session) -> None:
      await record_run(session, cost=Decimal("10"))
      with pytest.raises(SpendLimitExceeded):
          await ensure_budget(session, monthly_limit=Decimal("10"))


  async def test_guard_ignores_previous_months(session, last_month) -> None:
      await record_run(session, cost=Decimal("10"), at=last_month)
      await ensure_budget(session, monthly_limit=Decimal("10"))


  def test_unknown_model_is_an_error() -> None:
      with pytest.raises(UnknownModelPrice):
          price_for("unlisted-model")
  ```

- [ ] **Step 2 — Verify failure, implement, verify pass.** Read prices from the official pricing page and store URL and date. Price cache reads and writes separately if used. Record failed and refused calls too. When a server-side fallback runs, price each attempt by the model that served it.
- [ ] **Step 3 — Quality gate and commit.** `feat(runs): track LLM cost per run and enforce monthly spend limit`

## Task 12: Grounded brief generator

**Status:** TODO · **Estimate:** 15 h (part A ≈ 4 h, part B ≈ 5 h, part C ≈ 6 h) · **Depends on:** T11 · **Branches:** `feature/tm-012-brief-context`, `feature/tm-012-brief-generation`, `feature/tm-012-brief-evals`

Generates content briefs whose every claim points at a retrieved chunk, and measures whether those chunks really support the claim.

**Files:**
- Create: `src/topicmesh/gsc/{__init__,import_}.py`, `src/topicmesh/briefs/{__init__,schema,context,prompt,generate,validate}.py`, `src/topicmesh/api/briefs.py`, `migrations/versions/0006_gsc_queries.py`
- Create: `evals/briefs.py`, `evals/datasets/brief_topics.jsonl`, `docs/adr/0006-brief-generation.md`
- Modify: `src/topicmesh/{mcp_server,cli,config,models}.py`, `src/topicmesh/api/app.py`, `README.md`
- Test: `tests/gsc/`, `tests/briefs/`, `tests/api/test_briefs.py`, `tests/test_mcp_server.py`

**Acceptance criteria:**
- Search Console import idempotent
- Output parsed into the Pydantic schema; zero unparsed responses on the eval set
- Refusal and `max_tokens` stop reasons handled explicitly
- Brief evals (a)–(c) recorded per run; judge–human κ on ≥ 30 pairs; validation failure rate ≤ 10%
- One brief produces a trace with retrieval, embedding and Claude spans
- README updated; tag `v0.2.0`

### Part A — import and context (S10)

- [ ] **Step 1 — Decide the Search Console source:** dashboard export or direct API. Default: file export, because it adds no credentials.
- [ ] **Step 2 — Failing tests.** Importing the same synthetic export twice leaves row counts unchanged. The same key with new metrics updates the row. Context contains own pages, competitor chunks and related queries, and stays under the token limit.
- [ ] **Step 3 — Implement** the import, `POST /briefs/context` and MCP `get_brief_context`. No Claude call.
- [ ] **Step 4 — Quality gate and commit.** `feat(briefs): add Search Console import and brief context endpoint`

### Session 11

### Part B — generation and validation (S11)

- [ ] **Step 1 — Verify the API surface** in current docs: `messages.parse`, `effort`, fallbacks, OpenTelemetry support. The model is `claude-opus-5-6` (P7). It needs standard 30-day data retention; only a zero-retention organisation has to act. The `server-side-fallback-2026-07-01` beta with `fallbacks: "default"` was confirmed in the docs on 2026-12-27, for the Claude API and not for Batches.
- [ ] **Step 2 — Failing validator tests.**

  ```python
  def test_citation_outside_retrieved_context_is_rejected(brief, context) -> None:
      brief.claims[0].chunk_ids = [999_999]
      assert codes(validate_brief(brief, context)) == {"unknown_chunk"}


  def test_claim_without_citation_is_rejected(brief, context) -> None:
      brief.claims[0].chunk_ids = []
      assert codes(validate_brief(brief, context)) == {"uncited_claim"}


  def test_link_to_non_indexable_page_is_rejected(brief, context) -> None:
      brief.internal_links[0].url = context.noindex_url
      assert codes(validate_brief(brief, context)) == {"invalid_link_target"}


  def test_brief_duplicating_an_own_page_is_flagged(duplicate_brief, context) -> None:
      assert codes(validate_brief(duplicate_brief, context)) == {"duplicate_target"}
  ```

  Generation tests use a stubbed SDK client and cover success, refusal, `max_tokens`, a timeout, an exceeded budget (no call is made) and a recorded run for each outcome.

- [ ] **Step 3 — Implement.** Retrieved page text is delimited in the prompt and treated as data, because competitor pages are untrusted input. Pass the tracer provider to the SDK and keep `content_mode` at `metadata_only`. Calibrate the duplicate threshold on a labelled sample and record it in ADR 0006.
- [ ] **Step 4 — Entry points.** `POST /briefs`, the CLI command and MCP `draft_brief`, each returning cost metadata.
- [ ] **Step 5 — One live brief.** Check the trace for retrieval, embedding and Claude spans, and the `runs` row for cost.
- [ ] **Step 6 — Quality gate and commit.** `feat(briefs): generate validated briefs with chunk citations`

### Session 12

### Part C — brief evals and release (S12)

- [ ] **Step 1 — Fix ≥ 15 topics** before reading any output. Commit topics only, without competitor text.
- [ ] **Step 2 — Estimate the cost** of a full run from the part B brief and get Adrian's approval.
- [ ] **Step 3 — Failing tests** for Cohen's κ (perfect agreement = 1, chance-level = 0), position swapping, and tie handling.
- [ ] **Step 4 — Run (a) deterministic checks, (b) citation support, (c) pairwise grounded vs ungrounded.** Adrian labels ≥ 30 claim–chunk pairs before seeing the judge's labels. The judge prompt is separate from the generation prompt.
- [ ] **Step 5 — Choose the default effort** from these results. If validation failures exceed 10%, fix retrieval or the prompt before anything else.
- [ ] **Step 6 — Record** κ, N, CIs, cost per run and the self-preference caveat in ADR 0006 and the README. Independent review of the claims.
- [ ] **Step 7 — Quality gate, commit, release.** `test(evals): add brief evals with judge agreement`. After merge, tag `v0.2.0`; ask before pushing it.

### GATE v0.2

- [ ] Brief evals (a)–(c) recorded
- [ ] Judge–human κ reported
- [ ] Cost per brief known

---

# Release v0.3.0 — cannibalization

### Session 13

## Task 13: Keyword cannibalization detection

**Status:** TODO · **Estimate:** 7 h · **Depends on:** T12 (Search Console import) · **Branch:** `feature/tm-013-cannibalization`

Finds own pages that compete for the same meaning. Starts with a data audit, because small sites may not have enough data to find anything.

**Files:**
- Create: `src/topicmesh/cannibalization/{__init__,detect}.py`, `src/topicmesh/api/cannibalization.py`, `docs/adr/0003-cannibalization-thresholds.md`
- Modify: `src/topicmesh/{mcp_server,cli,config}.py`, `src/topicmesh/api/app.py`, `README.md`
- Test: `tests/cannibalization/test_detect.py`, `tests/test_mcp_server.py`

**Acceptance criteria:**
- Data audit recorded before implementation
- Precision on ≥ 30 hand-labelled candidate pairs reported with N; thresholds documented in ADR 0003
- Each finding includes evidence rows and a suggested action
- README updated; tag `v0.3.0`

- [ ] **Step 1 — Data audit.** Count multi-page query groups per own site over the full retention window. Record only aggregates in ADR 0003 and commit it. Below ~20 groups, skip steps 2–3 and ship only the content-overlap check.
- [ ] **Step 2 — Failing tests** on synthetic rows:

  ```python
  def test_inflected_and_reordered_queries_share_a_group() -> None:
      groups = group_queries(["remont łazienki", "łazienki remont", "remonty lazienki"])
      assert len(groups) == 1


  def test_one_off_impressions_are_not_flagged() -> None:
      rows = [row("/a", impressions=500), row("/b", impressions=1)]
      assert detect(rows, min_impressions=10, min_share=0.1) == []


  def test_split_group_is_flagged_with_evidence_and_action() -> None:
      finding = detect([row("/a", impressions=60), row("/b", impressions=40)], min_impressions=10, min_share=0.1)[0]
      assert {r.page for r in finding.evidence} == {"/a", "/b"}
      assert finding.action in {"consolidate", "differentiate", "canonicalize", "interlink"}
  ```

  Grouping uses the Postgres stemmer, so the first test runs against the database. If the stemmer does not unify these forms, record it as a measured failure mode and choose another example.

- [ ] **Step 3 — Implement** normalised grouping, flagging and classification. Add the embedding merge only if it raises precision on the labelled sample.
- [ ] **Step 4 — Content-overlap check** for own-page pairs above a calibrated similarity threshold.
- [ ] **Step 5 — Validate.** Adrian labels ≥ 30 candidate pairs. Report precision with N and a CI, and set the defaults in ADR 0003.
- [ ] **Step 6 — Entry points.** `GET /sites/{id}/cannibalization`, the CLI command and MCP `find_cannibalization`.
- [ ] **Step 7 — Quality gate, commit, release.** `feat(cannibalization): detect competing pages by query meaning`. Update the README. After merge, tag `v0.3.0`; ask before pushing it.

### GATE v0.3

- [ ] Precision on the labelled sample recorded with N
- [ ] Thresholds in ADR 0003

---

# Off the public release path

### Session 14

## Task 14: Consumer integrations

**Status:** TODO · **Estimate:** 5 h · **Depends on:** T12 · **Branch:** set by each private repository

Puts topicmesh to work in the SEO dashboard and the content-writing skill. All code and details stay in those private repositories.

**Files:** none in this repository.

**Acceptance criteria:**
- Dashboard job calls the API with timeouts/retries and degrades gracefully when it's down
- Content skill uses MCP tools in a real writing session

- [ ] **Step 1 — Dashboard client.** Write failing tests for a timeout, a 5xx with retry, and an unavailable service; then implement the client and job behind a feature flag.
- [ ] **Step 2 — Brief flow.** Call `POST /briefs/context` from the dashboard's own brief flow.
- [ ] **Step 3 — Content skill.** Register the MCP server and complete one real writing session.
- [ ] **Step 4 — API gaps.** If the API shape must change, change it here first, with tests.

---

## Open questions

| Question | Decided in |
|---|---|
| Embedding model | T5 |
| Public benchmark task | decided: SciFact-PL, ADR 0001 |
| Lexical configuration (a)–(d) | T4 |
| Tracing backend | T9 |
| Search Console source | T12 part A |
| Brief effort level and judge model (default: `claude-opus-5-6`) | T12 part C |
| Deployment: memory budget and PostgreSQL 19 on the VPS | T5 measures; deployment itself has no task in the spec |
| Critique-and-revise loop | post-MVP |

## Validation log

<!-- Append per-session entries here. Format:
### S{n} — <slug> (<date>)
- Finding F-XXX-NNN: <PASS/FAIL/PARTIAL> — <one-line>
-->
