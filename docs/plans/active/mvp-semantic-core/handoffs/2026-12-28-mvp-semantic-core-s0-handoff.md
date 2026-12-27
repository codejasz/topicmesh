# Handoff prompt — S0 mvp-semantic-core

> **Master plan:** [§S1](../plan.md#session-1)

Bootstrap handoff: planning is finished, no code exists yet. The next session is S1 and starts with `/flow-open`.

## Done

- Spec revised after independent review — commit `50eaa9f`; verification: all 14 required sections present.
- Session flow installed — commits `eee0acc`, `3d10c1d`, `0a11e15`; verification: preflight exits 0.
- Master plan written — commit `a0ecda4`; verification: a script confirmed that all 47 acceptance criteria are copied verbatim from the spec and that task and session estimates both sum to 89.5 h.
- T1 image check run early on `pgvector/pgvector:1.0.0-pg19` — verification: PostgreSQL 19.0, `vector` 1.0.0, `unaccent` 1.1 and `polish` available in a temporary container. The image is loaded locally.
- Planned dependencies resolved for Python 3.15 with wheels only — verification: `uv pip compile` succeeded, including SQLAlchemy 2.1.10 and torch 2.16.0. Nothing was installed.

## Open / deferred

- Push of `chore/bootstrap-spec` and merge of PR #1 — deferred, because pushing needs Adrian's decision. **S1 depends on it.**
- All implementation, T1–T14 — not started, see the plan.
- Deployment to the VPS — the spec has no task for it; listed in the plan's open questions.

## State snapshot

| Repo | Branch | HEAD |
| --- | --- | --- |
| topicmesh | chore/bootstrap-spec | `a0ecda4` |

HEAD is the plan commit. The commit that adds this handoff follows it, and merging PR #1 adds more; that drift is expected.

- **Prod:** none
- **CI:** none until T1 adds it
- **Uncommitted WIP:** none

## Memory updates

- `windows-network-tls-corruption.md` — created; large downloads fail on the development machine, with a workaround
- `windows-only-dev.md` — unchanged, still valid

## Pre-flight

```bash
bash docs/workflow/preflight.sh
```

Expected HEAD of the primary repo: `a0ecda4` or a descendant. After a squash merge of PR #1 the SHA differs; then check that `plan.md` exists on `main`.

## Pre-resolved decisions

From the spec, "Resolved during spec review (2026-12-24)":

- **Fixture corpus:** the operator's two live sites — one owned, one published with its owner's written consent (recorded outside the repo). Competitor pages are never committed.
- **Search Console in the repo:** query texts may be committed only for properties whose owner agreed to it, after manual review and without metrics; everything else stays in `evals/private/`.
- **First public tag:** v0.1.0 = retrieval + evals + internal links + MCP + tracing; briefs and cost in v0.2.0; cannibalization in v0.3.0.
- **Public benchmark tier:** one small PIRB / BEIR-PL task, used in T4–T6 for selection, not committed and not in CI.
- **Lexical baseline:** PostgreSQL 19 Snowball `polish` (released 2026-11-19), not exact-form matching.

From planning (2026-12-27 and 2026-12-28), full text in the plan under "Plan-level resolutions":

- **SQLAlchemy:** 2.1, replacing 2.0 from the spec. T1 updates `CLAUDE.md`.
- **Claude model:** `claude-opus-5-6`, replacing `claude-opus-5-5` from the spec.
- **Relevance grading:** UMBRELA prompt and 0–3 scale, validated by Adrian on 15 blind queries. Rationale: full hand grading costs hours, while unvalidated LLM labels are weak evidence. Escalate if binary κ is below 0.4.
- **Python:** 3.15. Rationale: current stable, and all planned dependencies have wheels. Escalate if a T1 dependency fails at runtime.
- **Local setup:** code and tests run natively through `uv`; Docker runs the database. The full compose stack is checked in CI.

## Next session — S1

- **Scope:** Task 1, project skeleton and infrastructure, all steps.
- **Estimate:** 5 h
- **Branch:** `feature/tm-001-skeleton`, from `main` after PR #1 is merged
- **Key files:**
  - `pyproject.toml`
  - `docker-compose.yml`
  - `src/topicmesh/api/app.py`
  - `migrations/versions/0001_extensions.py`
  - `.github/workflows/ci.yml`
- **Expected starting state:** PR #1 merged, `main` pulled, Docker Desktop running, `uv --version` works in a new terminal.

## Pre-tasks from S0 retro

No retro exists for S0. Before the main scope:

- Confirm that PR #1 is merged. If it is not, stop and ask Adrian; a branch from the current `main` has neither the plan nor the flow scripts.
- Start Docker Desktop and check `docker info`.

## Gotchas

- Development is on Windows with Git Bash only; no Linux parity work for now (see `windows-only-dev.md`).
- A hook blocks `cd X && cmd`. Use absolute paths or `git -C`.
- The repository is public: no private data, Search Console metrics, competitor text or local machine paths, including in handoffs and PR descriptions.
- `preflight.checks` is empty. T1 adds `uv run ruff check`, `uv run mypy` and `uv run pytest` as non-blocking.
- Large downloads fail on this machine with TLS decryption errors, so `docker pull` and `uv sync` may need retries (see `windows-network-tls-corruption.md`). The database image is already loaded; do not pull it again.
- Port 5432 belongs to a local PostgreSQL 16. The project database uses 5433.
- A terminal opened before the installation does not see `uv` in `PATH`.

## Scope guard

- Ignore ingest, evals and retrieval — they wait for S2 and later.
- Ignore local embedding models and torch — they wait for T5.
- Ignore VPS deployment — it has no task yet.
- Do not edit the spec. New findings go to the retro or to the plan's resolutions.
