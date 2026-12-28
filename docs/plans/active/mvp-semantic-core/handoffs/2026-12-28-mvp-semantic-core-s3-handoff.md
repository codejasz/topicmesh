# Handoff prompt — S3 mvp-semantic-core

> **Master plan:** [§S4](../plan.md#session-4)

## Done

- PR #3 (T2) merged as `2c4e3ff`.
- T3 part A, eval harness — PR #5, commits `2ff8254`, `0171410`, `f655e40`, `9030c7e`, `72b7f9b`; verification: 62 tests pass, and the gate failed on an injected regression ([run](https://github.com/codejasz/topicmesh/actions/runs/52402105759), PR #4, closed).

## Open / deferred

- Merge of PR #5 — follows the commit of this handoff. **S4 depends on it.**
- T3 part B and T4–T14 — not started, see the plan.
- FAQ splitting, the `<body>` fallback and the preflight exit code — see `retros/retro-backlog.md`.
- Deployment to the VPS — the spec has no task for it; listed in the plan's open questions.

## State snapshot

| Repo | Branch | HEAD |
| --- | --- | --- |
| topicmesh | feature/tm-003-eval-harness | `72b7f9b` |

HEAD is the last code commit. The commit that adds this handoff follows it, and merging PR #5 adds more; that drift is expected.

- **Prod:** none
- **CI:** green on PR #5 at `72b7f9b`
- **Uncommitted WIP:** none

## Memory updates

- None. `memoryDir` is not configured for this repository.

## Pre-flight

```bash
docker compose up -d --wait db
bash docs/workflow/preflight.sh
```

Expected HEAD of the primary repo: `72b7f9b` or a descendant. All three checks must show a tick. `exit 127` means that `uv` is missing from `PATH`, and preflight still reports OK in that case.

## Pre-resolved decisions

The decisions in the S0–S2 handoffs and the plan's "Plan-level resolutions" still apply. From S3:

- **Benchmark:** SciFact-PL. Adrian accepted the missing licence of the Polish text on 2026-12-28, on the conditions in ADR 0001: download on demand, never commit, publish only aggregates.
- **Queries without a relevant page:** left out of every metric and listed in the report. Rationale: one N for all metrics. The strata targets (≥ 15 each) should therefore count scored queries.
- **nDCG gain:** the grade itself, as in trec_eval. Ungraded pages count as 0, and the report prints how many are in the top 5.
- **Dataset change:** the baseline stores a fingerprint of the corpus and the queries. Any edit fails the gate until the baseline is updated with a justification in the PR.
- **Row format:** the models in `evals/dataset.py` are the contract. Unknown fields such as clicks are rejected. `site` must be the root URL in lower case with a trailing slash.

## Next session — S4

- **Scope:** Task 3, part B (Steps 1–7): frozen corpus, queries, grading, link holdout, review, baseline.
- **Estimate:** 9 h (plan estimate), including Adrian's blind grading of 15 queries
- **Branch:** `feature/tm-003-golden-sets`, from `main` after PR #5 is merged
- **Key files:**
  - `evals/datasets/` (new)
  - `evals/judge.py`, `evals/prompts/umbrela.yaml` (new)
  - `evals/baselines/retrieval.json` (new)
  - `evals/dataset.py`, `evals/run.py`
  - `.github/workflows/evals.yml`
- **Expected starting state:** PR #5 merged, `main` pulled, database container healthy, preflight passes with three checks.
- **Needed from Adrian:** confirmation that the site owner's written consent is on record (before Step 1 commits text), the blind grading, and approval of the judge's cost.

## Pre-tasks from S3 retro

- **A3:** when the golden set is committed, remove `--dataset` and `--baseline` from `evals.yml`, so the gate runs on real data. Until then recall@5 barely reacts, because the synthetic corpus has eight pages. It closes with Step 7; it cannot be done first.

## Gotchas

- `CorpusPage` has no links yet. The link holdout (Step 4) needs them, so extend the format before freezing the corpus; a later change alters the fingerprint.
- `store_extracted` writes `status` 200 and `indexable` true for every page of a frozen corpus.
- Evals use the default settings from code and ignore `.env`, so chunk sizes match CI.
- The evals and the tests share `topicmesh_test`. `evals.run` never commits.
- The benchmark suite takes about 50 s, most of it storing 5,183 documents.
- `docker` and `uv` can be missing from `PATH` in terminals opened before their installation.
- The repository is public: no private data, Search Console metrics, competitor text or local machine paths.

## Scope guard

- Ignore lexical and dense retrieval — they wait for T4 and T5.
- Ignore the `links` suite and its baselines — T7. Part B only builds the holdout data.
- Ignore chunking changes — they wait until the real baseline exists.
- Ignore benchmark tuning — SciFact-PL is used from T4.
- Do not edit the spec. New findings go to the retro or to the plan's resolutions.
