# Handoff prompt — S2 mvp-semantic-core

> **Master plan:** [§S3](../plan.md#session-3)

## Done

- PR #2 (T1) reviewed, fixed in `4bb7efc` and merged as `c45ea35`.
- T2, ingest pipeline — PR #3, commits `8b984ca`, `ea493f3`, `91e6b2b`, `f7ef1e2`; verification: CI jobs `quality` and `compose` are green, 38 tests pass, and two own sites (16 and 25 pages) show zero changed chunks on repeated runs.

## Open / deferred

- Merge of PR #3 — deferred, because it needs Adrian's approval. **S3 depends on it.**
- T3–T14 — not started, see the plan.
- FAQ splitting and the `<body>` fallback — deferred to later tasks, see `retros/retro-backlog.md`.
- Deployment to the VPS — the spec has no task for it; listed in the plan's open questions.

## State snapshot

| Repo | Branch | HEAD |
| --- | --- | --- |
| topicmesh | feature/tm-002-ingest | `f7ef1e2` |

HEAD is the last code commit. The commit that adds this handoff follows it, and merging PR #3 adds more; that drift is expected.

- **Prod:** none
- **CI:** green on PR #3 at `f7ef1e2`
- **Uncommitted WIP:** none

## Memory updates

- None. `memoryDir` is not configured for this repository.

## Pre-flight

```bash
docker compose up -d --wait db
bash docs/workflow/preflight.sh
```

Expected HEAD of the primary repo: `f7ef1e2` or a descendant. After a squash merge the SHA differs; then check that `src/topicmesh/ingest/service.py` exists on `main`.

All three checks must show a tick. `exit 127` means that `uv` is missing from `PATH`, and preflight still reports OK in that case.

## Pre-resolved decisions

The decisions in the [S0](2026-12-28-mvp-semantic-core-s0-handoff.md) and [S1](2026-12-28-mvp-semantic-core-s1-handoff.md) handoffs and the plan's "Plan-level resolutions" still apply. From S2:

- **S3 Step 1:** already satisfied; `evals/private/` has been ignored since `e734490`. Verify with `git check-ignore evals/private/x`, and add only the benchmark downloads and eval outputs.
- **Type checking `evals/`:** add it to `files` under `[tool.mypy]`. Rationale: the list is explicit, so a new top-level package is skipped silently.
- **Token count:** keep the approximation from ADR 0004. Rationale: the real tokenizer depends on the embedding model chosen in T5.
- **Boilerplate:** retrieval and candidate pools must filter on `chunks.is_boilerplate`. Rationale: flagged chunks stay in the table.
- **Page identity in evals:** use `documents.url` and skip documents without chunks. Rationale: redirects and 404s have a document row but no content.

## Next session — S3

- **Scope:** Task 3, part A (Steps 1–7): metrics, statistics, runner, CI gate, benchmark choice.
- **Estimate:** 6 h (plan estimate)
- **Branch:** `feature/tm-003-eval-harness`, from `main` after PR #3 is merged
- **Key files:**
  - `evals/` (new)
  - `.github/workflows/evals.yml` (new)
  - `docs/adr/0001-embedding-model.md` (new, benchmark and licence section only)
  - `src/topicmesh/models.py`
  - `tests/conftest.py`
- **Expected starting state:** PR #3 merged, `main` pulled, database container healthy, preflight passes with three checks.

## Pre-tasks from S2 retro

None blocking. All P1 items were closed in S2. Before the main scope, confirm that PR #3 is merged.

## Gotchas

- `ingest_site` flushes but does not commit; the caller commits.
- `selectolax` 1.0 supports only `selectolax.lexbor`; its `css_first` also matches the node it is called on.
- The `tokenizers` 1.0 API differs from 0.x: `Tokenizer.encode` is gone.
- The local development database holds two ingested own sites. Tests use `topicmesh_test` and do not see them.
- `docker` and `uv` can be missing from `PATH` in terminals opened before their installation.
- Port 5432 belongs to a local PostgreSQL 16. The project database uses 5433.
- `migrations/env.py` calls `asyncio.run`, so Alembic cannot be started from inside a running event loop.
- Large downloads and DNS lookups can fail on the development machine; retry before debugging. This matters for the benchmark download.
- The repository is public: no private data, Search Console metrics, competitor text or local machine paths.

## Scope guard

- Ignore golden sets, grading and corpus export — they are part B, S4.
- Ignore lexical and dense retrieval — they wait for T4 and T5. S3 needs only the term-overlap ranker.
- Ignore chunking changes — they wait until the eval suite can measure them.
- Ignore VPS deployment — it has no task yet.
- Do not edit the spec. New findings go to the retro or to the plan's resolutions.
