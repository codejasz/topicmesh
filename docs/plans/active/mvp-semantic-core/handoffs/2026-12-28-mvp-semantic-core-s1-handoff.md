# Handoff prompt — S1 mvp-semantic-core

> **Master plan:** [§S2](../plan.md#session-2)

## Done

- T1, project skeleton and infrastructure — PR #2, commit `e734490`; verification: both CI jobs (`quality`, `compose`) are green, 3 tests pass against PostgreSQL 19, and `/health` returns 200 from the compose stack.

## Open / deferred

- Merge of PR #2 — deferred, because merging needs Adrian's review. **S2 depends on it.**
- T2–T14 — not started, see the plan.
- Deployment to the VPS — the spec has no task for it; listed in the plan's open questions.

## State snapshot

| Repo | Branch | HEAD |
| --- | --- | --- |
| topicmesh | feature/tm-001-skeleton | `e734490` |

HEAD is the code commit. The commit that adds this handoff follows it, and merging PR #2 adds more; that drift is expected.

- **Prod:** none
- **CI:** green on PR #2 at `e734490`
- **Uncommitted WIP:** none

## Memory updates

- None. `memoryDir` is not configured for this repository.

## Pre-flight

```bash
docker compose up -d --wait db
bash docs/workflow/preflight.sh
```

The `pytest` check needs the database container. Expected HEAD of the primary repo: `e734490` or a descendant. After a squash merge the SHA differs; then check that `src/topicmesh/api/app.py` exists on `main`.

## Pre-resolved decisions

The decisions in the [S0 handoff](2026-12-28-mvp-semantic-core-s0-handoff.md) and the plan's "Plan-level resolutions" still apply. From S1:

- **Database host:** `127.0.0.1`, not `localhost`. Rationale: compose publishes the port on IPv4 only, and on Windows `localhost` cost about 2 s per connection.
- **Ruff scope:** `docs/` is excluded. Rationale: this Ruff version also formats code blocks in Markdown and would rewrite the plan.
- **HTTP client for ingest:** move `httpx` from the dev group to runtime dependencies. Rationale: the plan's tests use an httpx mock transport, so the fetcher needs it at runtime.

## Next session — S2

- **Scope:** Task 2, ingest pipeline, all steps.
- **Estimate:** 9 h (plan estimate)
- **Branch:** `feature/tm-002-ingest`, from `main` after PR #2 is merged
- **Key files:**
  - `src/topicmesh/ingest/`
  - `src/topicmesh/models.py`
  - `src/topicmesh/cli.py`
  - `migrations/versions/0002_sites_documents_chunks_links.py`
  - `docs/adr/0004-content-extraction.md`
- **Expected starting state:** PR #2 merged, `main` pulled, database container healthy, preflight passes with three checks.

## Pre-tasks from S1 retro

None blocking. No retro was written for S1; the protocol requires one from session 2. Before the main scope, confirm that PR #2 is merged.

## Gotchas

- Port 5432 belongs to a local PostgreSQL 16. The project database uses 5433.
- Tests run only on a database whose name ends in `_test`; `conftest.py` creates it and migrates it once per run.
- `migrations/env.py` calls `asyncio.run`, so Alembic cannot be started from inside a running event loop. The test fixture that migrates is synchronous for this reason.
- `alembic` autogenerate sees only tables imported through `topicmesh.models`.
- Several code samples in the plan are longer than 100 characters; run `ruff format` after copying them into tests.
- `docker` and `uv` are missing from `PATH` in terminals opened before their installation. Start the session from a new terminal.
- Large downloads and DNS lookups can fail on the development machine; retry before debugging.
- The repository is public: no private data, Search Console metrics, competitor text or local machine paths.

## Scope guard

- Ignore evals and golden sets — they wait for S3 and S4.
- Ignore retrieval, full-text configuration and embeddings — they wait for T4 and T5.
- Ignore VPS deployment — it has no task yet.
- Do not edit the spec. New findings go to the retro or to the plan's resolutions.
