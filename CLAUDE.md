# topicmesh — project instructions

Semantic SEO service: hybrid retrieval over site content, competitor pages and Search Console queries; internal-link suggestions, cannibalization detection, grounded content briefs; REST API, CLI and MCP server.

## Source of truth

- Scope and design: `docs/plans/active/mvp-semantic-core/spec.md`
- Execution plan (after `/create-plan`): `docs/plans/active/mvp-semantic-core/plan.md`
- Decisions with measured numbers: `docs/adr/`

## This is a public repository

- Never commit non-public client data, Search Console metrics or raw exports, private URLs, local machine paths or secrets.
- Fixture corpus: the operator's own sites only (owned, or published with the site owner's written consent recorded outside the repo). Competitor pages are referenced by URL and fetched at eval time, never committed. Record provenance per row.
- `.env` and local data directories stay ignored.

## Stack and conventions

- Python, version pinned in `.python-version`; `uv` for dependencies and running tools; `src/` layout.
- FastAPI, Pydantic v2 (`pydantic-settings` for config), SQLAlchemy 2.0 async + Alembic, PostgreSQL + pgvector.
- Tests: pytest against a real Postgres — no SQLite stand-in for SQL or vector queries.
- Quality gates: Ruff (lint + format) and mypy in strict mode, enforced in CI.
- Claude only through the official `anthropic` SDK; structured outputs via `messages.parse` / `output_config.format`; model and effort set explicitly in config.
- Code, docs, commit messages and PR descriptions in English.

## Evals

- Any change to ingest, chunking, embeddings or retrieval runs the retrieval eval suite; report the delta in the PR.
- Updating a committed baseline requires a written justification in the PR.
- Golden sets and eval claims get an independent review (a fresh subagent that sees only the data and the claims) plus a human spot check before they count.
- Report results as measured, including negative ones.

## Git

- Conventional commits with scope, e.g. `feat(retrieval): …`, `test(evals): …`.
- Branches: `feature/<id>-<slug>`, `fix/<id>-<slug>`, `chore/<slug>`.
- No direct pushes to `main`; PRs need green CI and review.
