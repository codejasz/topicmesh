# Retro — S2 mvp-semantic-core

> **Written:** 2026-12-28, at session close
> **Plan session:** [§S2](../plan.md#session-2)
> **Handoff:** [2026-12-28-mvp-semantic-core-s2-handoff.md](../handoffs/2026-12-28-mvp-semantic-core-s2-handoff.md)

## ✅ What went well

- Extractors were compared on 41 real pages before any extraction code was written. trafilatura kept 28% of the words on a pricing page, so the choice in ADR 0004 rests on numbers.
- Reading the page structure first exposed a gap in the "same hash on ≥ 3 pages" rule: a short call to action merges with its neighbour and gets a different hash on each page. Repeated sections are now isolated before chunking.
- Running on two live sites confirmed idempotency outside the fixtures: zero changed chunks on repeated runs.

## ❌ What went wrong

- PR #2 left S1 with two defects that its green CI did not show: a socket-based Postgres healthcheck and no `.gitattributes`. The CRLF checkout made the handoff validation report every section as missing. — Severity: P1
- The sitemap parser accepted DTDs from untrusted sites. An automated security review found it after the push; neither the tests nor the author did. — Severity: P1
- A page outage would have changed chunks on healthy pages, because the repetition count dropped below the threshold. It was noticed only while correcting a wrong test expectation. — Severity: P1
- A long FAQ can be split between a question and its answer (seen in one of the 14 inspected chunks). — Severity: P2
- The `<body>` fallback for pages without `<main>` is covered by one synthetic test and was never run on a real site. — Severity: P2

## Action points

| ID | Severity | Action | Status | Resolution |
| --- | --- | --- | --- | --- |
| A1 | P1 | Probe Postgres over TCP, pin LF line endings | CLOSED in this session | `4bb7efc` |
| A2 | P1 | Reject sitemaps that declare a DTD | CLOSED in this session | `f7ef1e2` |
| A3 | P1 | Count failed pages with their stored text | CLOSED in this session | `91e6b2b` |
| A4 | P2 | Keep a question and its answer in one chunk | ACCUMULATES | `retro-backlog.md` |
| A5 | P2 | Measure the `<body>` fallback on real pages | ACCUMULATES | `retro-backlog.md` |
