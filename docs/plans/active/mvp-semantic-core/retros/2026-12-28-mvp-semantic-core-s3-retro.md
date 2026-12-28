# Retro — S3 mvp-semantic-core

> **Written:** 2026-12-28, at session close
> **Plan session:** [§S3](../plan.md#session-3)
> **Handoff:** [2026-12-28-mvp-semantic-core-s3-handoff.md](../handoffs/2026-12-28-mvp-semantic-core-s3-handoff.md)

## ✅ What went well

- The gate was proven in CI, not only in a unit test: PR #4 reversed every ranking and its Evals run failed on MRR@10 and nDCG@5.
- The frozen corpus is stored through the ingest path, so the five repeated calls to action were flagged as boilerplate without any eval-specific code.
- The benchmark files were inspected before the loader was written, so the revisions and SHA-256 sums are pinned from the start.

## ❌ What went wrong

- The plan asked part A for a runner and a gate on data that only part B creates. It was noticed when the session opened, not when the plan was written. — Severity: P1
- A `site` value without the trailing slash would have scored 0 on every query and produced an all-zero baseline without an error. The review found it, not the author's tests. — Severity: P1
- Recall@5 did not change when the ranking was reversed, because the synthetic corpus has only eight pages. On this corpus the gate relies on MRR@10 and nDCG@5. — Severity: P1
- Preflight reported OK while none of its three checks had run (`uv` missing from `PATH`, exit 127). — Severity: P2

## Action points

| ID | Severity | Action | Status | Resolution |
| --- | --- | --- | --- | --- |
| A1 | P1 | Gate on a synthetic corpus until part B | CLOSED in this session | `f655e40`, plan P10 |
| A2 | P1 | Reject site roots that match no stored page | CLOSED in this session | `72b7f9b` |
| A3 | P1 | Point the gate at the real golden set | DEFERRED to S4 | handoff, Pre-tasks |
| A4 | P2 | Make preflight distinguish "not run" from "passed" | ACCUMULATES | `retro-backlog.md` |
