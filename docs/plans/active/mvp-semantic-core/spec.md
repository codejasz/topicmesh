# topicmesh — MVP: semantic core for site content, queries and competitors

> **Master plan:** TBD post-spec approval (plan-creator)
> **Previous phase:** none — new project
> **Created:** 2026-12-23
> **Revised:** 2026-12-24 — independent review applied (findings R-01…R-08); components renumbered to build order

## Problem

Small-site SEO work keeps asking the same four questions:

1. *Which of my pages already covers this topic?* — needed before writing anything new.
2. *Which pages compete for the same queries?* (keyword cannibalization) — visible in Search Console data, but only if queries are grouped by meaning, not by exact text.
3. *Where should I add internal links?* — today done by memory and grep.
4. *What should a new article cover that my site and competitors don't?* — today an LLM writes a content brief from a prompt, without retrieving the site's actual content, so the brief can't be checked against sources, its quality isn't measured, and its cost isn't tracked.

Commodity tools cover parts of this: page-level embedding similarity in crawlers, cannibalization reports keyed on tracked keywords, LLM-written briefs. What is rarely published is how well their retrieval actually works — least of all for Polish.

Polish is the hard case: seven grammatical cases turn one keyword into a dozen surface forms. Exact matching fails; stemming (PostgreSQL 19 ships a Snowball Polish stemmer) helps but has known failure modes — stem alternation (*łazienka* / *łazience*), over-stemming of short words. Whether dense retrieval adds value over a Polish stemmer on small, keyword-optimised sites is the empirical question this project measures. A private SEO dashboard that the author maintains already hit this wall (content-gap analysis by heading comparison was flagged as unreliable for Polish morphology) and has cannibalization detection on its roadmap but not built.

topicmesh is a small, self-hostable Python service that builds a semantic index of a site, its competitors' pages and its Search Console queries, and answers those four questions through a REST API, a CLI and an MCP server — with retrieval and generation quality measured by evals in CI (every number reported with its sample size and confidence interval, including negative results) and LLM cost visible per request.

## Out of scope (this MVP)

- **Rank tracking, backlinks, Core Web Vitals** — the consuming SEO dashboard already does these.
- **Web UI / multi-tenant SaaS** — API, CLI and MCP only; one operator, a handful of sites.
- **JavaScript-rendered pages** — static HTML fetch only; every target site is statically generated.
- **Automatic publishing of content** — briefs are drafts for a human writer; nothing is committed to a site.
- **Fine-tuning or training models** — off-the-shelf embedding models and Claude only.
- **LangGraph / agentic brief workflow** — only if a critique-and-revise loop measurably beats a single grounded call on the brief evals (post-MVP decision, see Open questions).
- **Learned reranker** — no labeled data to train one; a cross-encoder reranker is a post-MVP experiment gated on eval gains.
- **Languages beyond Polish and English in evals** — the design is multilingual, the golden sets are not.
- **Competitor page text or Search Console metrics in the repository** — competitor pages are fetched at eval time; Search Console metrics stay local.

## Architecture (MVP scope)

```
  sitemap.xml ─┐
  page HTML  ──┼──► Ingest (discover → fetch → extract → chunk → hash → boilerplate flag)
  GSC rows   ──┘          │
                          ▼
              ┌────────────────────────────────────────────┐
              │ PostgreSQL 19 + pgvector 1.x               │
              │ sites · documents · chunks · embeddings    │
              │ links · gsc_queries · runs (cost, latency) │
              └────────────────────────────────────────────┘
                          │
                          ▼
     Hybrid retrieval: dense (pgvector) + lexical (Postgres FTS, Snowball `polish`)
                    fused with Reciprocal Rank Fusion
               │                 │                     │
     Internal-link       Cannibalization        Grounded brief
     suggestions         detection              generator
     (no LLM)            (no LLM)               (context-only endpoint, or Claude API with
                                                 structured output + chunk-id citations, validated)
               └────────┬────────┴─────────────────────┘
                        ▼
          FastAPI (REST)    MCP server (stdio)    CLI (typer)
                │                  │
     SEO dashboard worker    Claude Code skills (content writing)

  Evals: domain golden sets (strata, bootstrap CIs) + one public Polish benchmark task
         → deterministic CI regression gate
  Tracing: OpenTelemetry spans (own spans; Anthropic SDK spans from v0.2) → OTLP backend (e.g. Langfuse)
  Releases: v0.1.0 retrieval + evals + links + MCP · v0.2.0 grounded briefs + cost · v0.3.0 cannibalization
```

## Components — detail

### 1. Project skeleton and infrastructure

- **Path:** repo root, `src/topicmesh/`, `migrations/`, `tests/`, `.github/workflows/ci.yml`, `docker-compose.yml`, `Dockerfile`
- **How invoked:** `docker compose up` (Postgres with pgvector + API), `uv run pytest`, `uv run alembic upgrade head`
- **Inputs:** env config via `pydantic-settings` (`DATABASE_URL`, embedding provider settings, `ANTHROPIC_API_KEY`)
- **Procedure:**
  1. `uv` project, `src/` layout, Python version pinned in `.python-version` (current stable, checked at start).
  2. FastAPI app factory, `/health` endpoint, structured logging.
  3. SQLAlchemy 2.0 (async, `asyncpg`) + Alembic. Database: PostgreSQL 19 with pgvector ≥ 1.0 (`pgvector/pgvector:pg19`); the first migration enables the `vector` and `unaccent` extensions.
  4. pytest with a real Postgres in tests (testcontainers or the compose service) — no SQLite stand-in for vector or full-text queries.
  5. Ruff (lint + format) and mypy in strict mode; CI runs lint, types, tests on push and PR.
- **Anti-patterns:** mocking the database in tests that exercise SQL, vector or full-text queries; config read from `os.environ` scattered across modules.
- **Red flags — STOP:** pgvector, `unaccent` or the `polish` text search configuration not available in the chosen Postgres image → fix the image before writing models.

### 2. Ingest pipeline

- **Path:** `src/topicmesh/ingest/` (`sitemap.py`, `fetch.py`, `extract.py`, `chunk.py`), CLI `topicmesh ingest <site>`
- **How invoked:** CLI or `POST /sites/{id}/ingest`
- **Inputs:** site root URL (sitemap discovered from `robots.txt` or `/sitemap.xml`), site role (`own` / `competitor`)
- **Procedure:**
  1. Discover URLs from sitemap(s); respect `robots.txt`; polite rate limit and a fixed User-Agent.
  2. Fetch with `httpx` (async, bounded concurrency); store status, final URL, fetched-at.
  3. Extract main content and structure: title, meta description, `canonical`, `meta robots` (indexability), H1–H3, body text, outgoing internal links with anchor text and the paragraph they sit in. Library choice made in this task (candidates: a main-content extractor vs. targeted selectors per site generator); record the choice in an ADR.
  4. Chunk by heading sections with a token cap measured by the embedding model's tokenizer, a minimum chunk size (short sections such as FAQ items are merged), and small overlap; keep heading path as chunk metadata.
  5. Content hash per document and chunk → re-ingest is idempotent and only re-embeds changed chunks.
  6. Boilerplate flag: a chunk whose content hash appears on ≥ 3 pages of the same site (nav, footer, repeated CTA blocks) is flagged and excluded from retrieval and link suggestions.
  7. Competitor pages are stored in the local database only, never exported to the repository.
- **Anti-patterns:** fixed-size chunking that cuts through headings; storing raw HTML as the retrieval unit; re-embedding unchanged content.
- **Red flags — STOP:** a site disallows crawling in `robots.txt` → skip it, don't work around it.

### 3. Eval harness and golden sets

- **Path:** `evals/` (`datasets/`, `private/` — gitignored, `harness.py`, `metrics.py`, `stats.py`, `baselines/*.json`), `.github/workflows/evals.yml`
- **How invoked:** `uv run python -m evals.run --suite retrieval|links|briefs`; CI on PR for the retrieval and links suites
- **Inputs:**
  - **Fixture corpus:** pages of the operator's own sites (owned, or published with the site owner's written consent recorded outside the repo), committed as extracted text with source URL and fetch date.
  - **Competitor pages:** never committed — listed by URL, fetched at eval time; only content hashes and measured metrics are recorded.
  - **Search Console:** query texts are committed only for properties whose owner agreed to it, after manual review and without clicks, impressions or positions. Raw exports and metrics live in the gitignored `evals/private/`; only aggregates (N, metric, CI, snapshot date) are committed.
  - **Public benchmark:** one small Polish retrieval task from PIRB / BEIR-PL whose licence permits this use (licence checked and recorded in ADR 0001 before use); downloaded at eval time, never committed, not run in CI.
- **Procedure:**
  1. **Query → page set, in labelled strata:** (a) Search Console queries for own pages, (b) inflected and diacritic-free variants, (c) paraphrase / intent queries written without looking at page titles. Relevance graded by hand (0/1/2) per (query, page) over a pooled candidate set; the page that earned the clicks is only a pre-fill. Target ≥ 60 queries, ≥ 15 per stratum. Stored as JSONL with provenance per row.
  2. **Internal-link holdout set:** in-body links on own pages, excluding navigation, CTA and listing targets. Query = the anchor's paragraph with the anchor text masked; the unmasked condition is reported separately as an upper bound. The hidden link is removed from the link graph during evaluation. Used by component 7.
  3. **Metrics:** page-level recall@{1,3,5}, MRR@10, nDCG@5 (chunks deduplicated to their page at first occurrence), reported per stratum. Every reported number carries N and a 95% bootstrap CI. System comparisons use a paired randomization test on per-query scores and count as a win only at p < 0.05; otherwise they are reported as "no measurable difference".
  4. **Determinism:** frozen corpus; embeddings cached by (content hash, model id); the fixture embeddings of the default model are committed or restored from the Actions cache, so CI never calls a paid API; eval runs use exact (non-ANN) vector search.
  5. **CI regression gate:** fails when a primary metric drops by more than one query's worth (1/N) against the committed baseline and always prints the per-query diff.
  6. **Brief suite** (component 12) runs on demand, not on every PR, because it costs money; its cost per run is printed and recorded.
  7. **Review:** golden sets and eval claims get an independent review (a fresh subagent that sees only the data and the claims) and a human spot check before they count. Golden-set edits after the first measured run are allowed only for documented labelling errors and are listed in the relevant ADR.
- **Anti-patterns:** golden sets generated by the model being evaluated, without human review; query sets written while looking at page titles; editing labels until a preferred system wins; private Search Console data or competitor text in the repo.
- **Red flags — STOP:** fixture corpus would need non-public client data to be meaningful → use own sites and public pages; private data never enters the repo. A stratum ends below 15 queries → report it as underpowered; don't merge strata to hide it.

### 4. Lexical retrieval — Polish full-text search

- **Path:** `src/topicmesh/retrieval/lexical.py`, `docs/adr/0002-lexical-search-polish.md`
- **How invoked:** internal; used by hybrid search (component 6) and as the baseline for every dense comparison
- **Inputs:** query text (a short query or a paragraph), site and role filters, `k`
- **Procedure:**
  1. Postgres full-text search on PostgreSQL 19, which ships a Snowball `polish` stemmer. Candidates compared by eval: (a) `simple` + `unaccent` (exact-form baseline), (b) built-in `polish`, (c) `unaccent` then `polish`, (d) a Hunspell/ispell Polish dictionary — only if (b) and (c) lose measurably on the inflection stratum.
  2. Query construction: long inputs (paragraphs) use an OR query (`to_tsquery` terms joined with `|`) ranked by `ts_rank_cd`; AND semantics (`plainto_tsquery` / `websearch_to_tsquery`) only where it wins on short queries.
  3. Diacritic-free queries are a required golden-set stratum (component 3).
  4. ADR 0002 reports each configuration per stratum with CIs and lists stemmer failure modes (stem alternation, over-stemming of short words) with examples from the fixture corpus.
- **Anti-patterns:** trusting a stemmer without a failure-mode list; AND-only queries for paragraph inputs (returns almost nothing and turns the baseline into a strawman).
- **Red flags — STOP:** the best lexical configuration loses to `simple` + `unaccent` → check tokenization and `unaccent` ordering before going further.

### 5. Embedding providers and dense retrieval spike

- **Path:** `src/topicmesh/embeddings/` (`base.py` protocol, `providers/*.py`), `src/topicmesh/retrieval/dense.py`, `docs/adr/0001-embedding-model.md`
- **How invoked:** internal; provider chosen by config
- **Inputs:** list of texts; model id; batch size
- **Procedure:**
  1. `Embedder` protocol: `embed_documents`, `embed_query`, `dimension`, `model_id`.
  2. Implement 2–3 candidates spanning local open-weight multilingual models (at least one Polish-specific model, e.g. from the MMLW series evaluated in PL-MTEB) and hosted embedding APIs. The exact candidates and their current versions are verified at the start of the task, not assumed.
  3. Embedding input variants: chunk text alone vs. "title › heading path › text".
  4. Dense retrieval: pgvector cosine distance. Exact search at fixture scale; an HNSW index only with its recall against exact search measured and recorded.
  5. Run the domain golden set (component 3) and the public benchmark task for each candidate; record recall / MRR / nDCG with CIs, embedding throughput, memory footprint on the target VPS, and cost per 1k chunks.
  6. Pick the default by measured quality first, then memory and operability; write the decision as ADR 0001 with the numbers.
  7. Embeddings table keyed by `(chunk_id, model_id)` so models can coexist during comparison.
- **Anti-patterns:** choosing a model from a leaderboard without running the project's own evals; mixing vectors from different models in one index.
- **Red flags — STOP:** no candidate beats the best lexical configuration (component 4) → record it in ADR 0001 as a result. It is a legitimate outcome on keyword-optimised sites, not proof that the golden set is wrong.

### 6. Hybrid fusion and search API

- **Path:** `src/topicmesh/retrieval/` (`fusion.py`, `search.py`), `GET /search`
- **How invoked:** API, CLI `topicmesh search`, MCP tool `search_site`
- **Inputs:** query text, site filter, document role filter (`own` / `competitor`), `k`
- **Procedure:**
  1. Run the best lexical configuration (component 4) and the default dense model (component 5) in parallel.
  2. Reciprocal Rank Fusion of both lists; return chunks with scores, document URL and heading path.
  3. Search endpoint exposes per-retriever scores and ranks for debugging.
  4. p95 search latency recorded on the public benchmark corpus (the fixture corpus is too small to be meaningful).
- **Anti-patterns:** tuning fusion weights by eyeballing single queries; returning documents without the matching chunk (breaks citations downstream).
- **Red flags — STOP:** hybrid does not beat the better single retriever (paired test) → ship the better single retriever and record why.

### 7. Internal link suggestions

- **Path:** `src/topicmesh/links/suggest.py`, `GET /pages/{id}/link-suggestions`, MCP tool `suggest_internal_links`
- **How invoked:** API, CLI, MCP
- **Inputs:** source page (URL or id), `k`, minimum score
- **Procedure:**
  1. For each non-boilerplate chunk of the source page, retrieve semantically closest chunks on other own pages.
  2. Exclude self, pages already linked from the source, boilerplate chunks, and non-indexable or canonicalized-away pages (component 2 metadata).
  3. Aggregate per target page; return target URL, matching source passage (candidate anchor location), target heading, score.
  4. Evaluate on the masked holdout (component 3) against two baselines: lexical OR query and popularity (targets ranked by in-link count). Additionally, 30 top-5 suggestions for pages without existing in-body links are rated useful / not useful by hand; precision@5 is reported.
  5. No LLM in the MVP; optional LLM anchor-text phrasing is a later toggle.
- **Anti-patterns:** suggesting links to pages already linked; ranking by page-level similarity only (loses *where* to place the link); evaluating with the anchor text left in the query.
- **Red flags — STOP:** suggestions dominated by boilerplate chunks → fix extraction or the boilerplate flag in component 2.

### 8. MCP server

- **Path:** `src/topicmesh/mcp_server.py`, entry point `topicmesh-mcp`
- **How invoked:** stdio transport from an MCP client (e.g. Claude Code)
- **Inputs:** tool arguments validated by Pydantic models
- **Procedure:**
  1. Official Python MCP SDK (package and version verified at task start).
  2. Tools by release, all thin wrappers over the same service layer the REST API uses: v0.1 `search_site`, `suggest_internal_links`; v0.2 `get_brief_context` (no LLM — for clients that write the brief themselves) and `draft_brief`; v0.3 `find_cannibalization`.
  3. Tool descriptions written for a model reader: what it returns, limits, when not to call it.
  4. Integration test: spawn the server, list tools, call each tool registered in the current release against the fixture DB.
- **Anti-patterns:** business logic inside MCP handlers; tools that return whole documents instead of ranked chunks with URLs.
- **Red flags — STOP:** a tool needs credentials the MCP client would have to pass in arguments → move them to server-side config.

### 9. Tracing (OpenTelemetry)

- **Path:** `src/topicmesh/observability.py`
- **How invoked:** initialized at app and CLI start
- **Inputs:** OTLP endpoint config (optional; console exporter in dev)
- **Procedure:**
  1. OpenTelemetry tracer provider; own spans around ingest stages, embedding batches, lexical, dense and fusion retrieval.
  2. From v0.2 the Anthropic Python SDK emits its own spans when given the same provider; its `content_mode` stays at the default `metadata_only`.
  3. Own spans carry ids, counts and timings — never chunk text.
  4. Backend: any OTLP-compatible tracing backend; Langfuse is the first target (cloud vs self-hosted decided in this task).
- **Anti-patterns:** logging prompts or page content with third-party personal data to an external backend.
- **Red flags — STOP:** tracing backend requires shipping full page content off-box → keep content out of spans (metadata only).

### 10. Showcase documentation and v0.1.0 release

- **Path:** `README.md`, `docs/architecture.md`, `docs/adr/`
- **How invoked:** n/a
- **Procedure:**
  1. README in English: the problem in three sentences, architecture diagram, eval results table (per stratum, with N, 95% CI, date and corpus size), quickstart (`docker compose up`, ingest a public site, run a search), design decisions linking ADRs.
  2. Results are reported as measured, including where hybrid or dense retrieval did not help.
  3. No competitor text republished in the README or docs.
  4. Tag `v0.1.0`, GitHub topics matching the actual code. Each later release (v0.2.0, v0.3.0) updates the eval table as part of its task.

### 11. LLM cost tracking and spend guard (v0.2)

- **Path:** `src/topicmesh/runs.py`, `runs` table migration
- **How invoked:** wraps every Claude API call made by the brief generator
- **Inputs:** API response usage; price table in config
- **Procedure:**
  1. Token usage and computed cost per brief stored in a `runs` table and returned in API response metadata.
  2. Prices come from a config table that records its source URL and date.
  3. Hard limits: max retrieved context tokens and `max_tokens` per brief; a configurable monthly spend guard refuses new briefs when exceeded.
- **Anti-patterns:** cost computed from hardcoded prices without a source and date.
- **Red flags — STOP:** cost cannot be attributed to a single brief (e.g. batched eval calls) → record batch cost per eval run instead of guessing per brief.

### 12. Grounded brief generator (v0.2)

- **Path:** `src/topicmesh/gsc/` (`import_.py`), `src/topicmesh/briefs/` (`schema.py`, `context.py`, `prompt.py`, `generate.py`, `validate.py`), `POST /briefs/context`, `POST /briefs`, MCP tools `get_brief_context`, `draft_brief`
- **How invoked:** API, CLI, MCP
- **Inputs:** target topic or keyword, site, optional competitor set
- **Procedure:**
  1. Search Console import (CSV/JSON export or the consuming dashboard's export), idempotent; distinct queries embedded. Raw rows stay in the local database.
  2. Retrieve context: own pages on the topic (to avoid creating a cannibalizing page), competitor chunks (coverage), related Search Console queries. Exposed on its own as `POST /briefs/context` / `get_brief_context` for consumers that generate the brief themselves.
  3. Generate with the Claude API through the official `anthropic` Python SDK: structured output parsed into a Pydantic model (`client.messages.parse` / `output_config.format`). The brief contains outline, must-cover subtopics, queries to target, internal links to add, and for every claim the ids of the chunks it is based on.
  4. Native API citations are not used here, because they cannot be combined with structured output formats; chunk-id citations are validated in code instead.
  5. Deterministic validation: every cited chunk id exists and was in the retrieved context; every suggested link target is a real, indexable own page; the brief's target does not duplicate an existing own page above a similarity threshold (calibrated on a labelled sample and recorded).
  6. Model: `claude-opus-5-5` with explicit `effort` (configurable; the default is set from the brief evals, not assumed). Server-side refusal fallbacks enabled on online calls (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`); not available on the Batches API, which eval runs may use.
  7. Brief evals on ≥ 15 fixed topics: (a) deterministic — parse rate, citation-validity rate, link-target validity, duplicate-target rate; (b) citation support — a judge labels claim–chunk pairs as supported / not supported; ≥ 30 pairs hand-labelled to report judge–human agreement (Cohen's κ); (c) pairwise grounded vs. ungrounded brief (same model, no retrieval), position-swapped, ties allowed. The judge defaults to the generator model; the self-preference risk is stated next to absolute scores (the pairwise comparison is between two outputs of the same model).
- **Anti-patterns:** free-text output parsed with regex; prompts that paste entire pages instead of retrieved chunks; judging with the same prompt that generated the brief; claiming "citations checked" when only citation ids are validated.
- **Red flags — STOP:** validation failure rate above 10% on the eval set → fix retrieval or the prompt before adding features.

### 13. Keyword cannibalization detection (v0.3)

- **Path:** `src/topicmesh/cannibalization/detect.py`, `docs/adr/0003-cannibalization-thresholds.md`, `GET /sites/{id}/cannibalization`, MCP tool `find_cannibalization`
- **How invoked:** API, CLI, MCP
- **Inputs:** Search Console rows imported by component 12; date window
- **Procedure:**
  1. Data audit first: count multi-page query groups per own site over the full Search Console retention window. Below ~20 groups, ship only the content-overlap check (step 5) and record the audit result.
  2. Group queries in two stages: (a) normalised form (`unaccent` + Polish stemmer, sorted tokens) as the baseline; (b) optional embedding merge of groups, kept only if it raises precision on the labelled sample.
  3. Flag a group when ≥ 2 own pages each have ≥ X impressions and ≥ Y% of the group's impressions in the window (X, Y in config; defaults recorded in ADR 0003).
  4. Classify each finding by suggested action (consolidate, differentiate, canonicalize, interlink) with the evidence rows attached.
  5. Content-overlap check (no Search Console needed): own-page pairs above a calibrated page-similarity threshold.
  6. Validation: precision on ≥ 30 hand-labelled candidate pairs, reported with N.
- **Anti-patterns:** exact-string query grouping (the problem this project exists to fix); embedding-only grouping of short queries (merges pages that are separated on purpose, e.g. a service page and a pricing article); flagging one-off impressions as cannibalization.
- **Red flags — STOP:** too little Search Console data to find any group → report it as a data problem; don't lower thresholds until noise looks like findings.

### 14. Consumer integrations (in other, private repositories)

- **Path:** SEO dashboard worker (new job type calling the REST API, `POST /briefs/context` for its own brief flow); content-writing Claude Code skill (MCP server configuration)
- **How invoked:** dashboard job queue; Claude Code session
- **Procedure:** HTTP client with timeouts and retries on the dashboard side; MCP server registered for the content skill; both behind a feature flag until evals are green. Off the public release path.
- **Red flags — STOP:** an integration needs changes to topicmesh's API shape → change the API here first, with tests, then integrate.

## Data flow

1. Operator registers a site (own or competitor) and runs ingest; URLs come from the sitemap, pages are fetched politely and extracted into documents and heading-based chunks with indexability metadata; repeated chunks are flagged as boilerplate.
2. Changed chunks are embedded with the configured model; vectors and full-text indexes (Snowball `polish`) are updated in Postgres.
3. A search request runs lexical and dense retrieval in parallel and fuses them with RRF.
4. Link suggestions reuse retrieval from each non-boilerplate chunk of a source page against other own, indexable pages, minus existing links.
5. Search Console rows are imported for own sites (from v0.2); distinct queries are embedded.
6. A brief request retrieves own pages, competitor chunks and related queries; it either returns that context, or calls Claude with a structured-output schema, validates citations and links in code, records tokens and cost, and returns the brief.
7. Cannibalization detection (v0.3) groups queries by normalised form and finds groups split across several own pages; a content-overlap check works without Search Console data.
8. The REST API serves the SEO dashboard; the MCP server serves Claude Code; both call the same service layer.
9. Evals replay golden sets against a frozen fixture corpus in CI and fail the build on regressions; the public benchmark task and the brief suite run on demand.

## Affected paths

**NEW files:**
- `pyproject.toml`, `uv.lock`, `.python-version`, `src/topicmesh/{__init__,config,db,models}.py`, `src/topicmesh/api/` — T1
- `migrations/` (Alembic env + versions) — T1, T2, T4, T5, T11, T12
- `docker-compose.yml`, `Dockerfile`, `.github/workflows/ci.yml` — T1
- `src/topicmesh/ingest/`, `src/topicmesh/cli.py` — T2
- `evals/` (incl. gitignored `evals/private/`), `.github/workflows/evals.yml` — T3
- `src/topicmesh/retrieval/lexical.py`, `docs/adr/0002-lexical-search-polish.md` — T4
- `src/topicmesh/embeddings/`, `src/topicmesh/retrieval/dense.py`, `docs/adr/0001-embedding-model.md` — T5
- `src/topicmesh/retrieval/{fusion,search}.py` — T6
- `src/topicmesh/links/` — T7
- `src/topicmesh/mcp_server.py` — T8 (extended in T12, T13)
- `src/topicmesh/observability.py` — T9
- `docs/architecture.md` — T10
- `src/topicmesh/runs.py` — T11
- `src/topicmesh/gsc/`, `src/topicmesh/briefs/` — T12
- `src/topicmesh/cannibalization/`, `docs/adr/0003-cannibalization-thresholds.md` — T13
- `tests/` mirroring `src/` — every task

**EDIT files:**
- `.gitignore` — T1 (`.env`, eval outputs, local data), T3 (`evals/private/`)
- `README.md` — T10 (v0.1 eval table), T12, T13 (table updates per release)
- consumer repositories (private): SEO dashboard worker and HTTP client; content skill MCP config — T14

## Build order

```
v0.1.0 — retrieval, evals, links, MCP
  T1 skeleton ──► T2 ingest ──► T3 eval harness + golden sets
                                   │
                                   ▼
                  T4 lexical (Polish FTS) ──► T5 embeddings spike + dense ──► T6 fusion + /search
                                                                                  │
                                                                                  ▼
                                   T9 tracing (any time after T1) ──► T7 links ──► T8 MCP (2 tools) ──► T10 README + tag
  GATE A (after T6): ADR 0001 and ADR 0002 with per-stratum numbers and CIs; shipped retrieval default
          is the best measured; retrieval baseline committed; CI gate fails on an injected regression.
  GATE v0.1: masked link-holdout recall@5 reported with CI against both baselines; precision@5 recorded;
          MCP integration test green; README table matches the committed baseline.

v0.2.0 — grounded generation
  T11 cost + spend guard ──► T12 brief generator (GSC import, context, generation, evals) ──► README update, tag
  GATE v0.2: brief evals (a)–(c) recorded; judge–human κ reported; cost per brief known.

v0.3.0 — cannibalization
  T13 (data audit first) ──► README update, tag
  GATE v0.3: precision on the labelled sample recorded with N; thresholds in ADR 0003.

Off the public release path
  T14 consumer integrations (private repositories, behind feature flags) — after v0.2.0.
```

## Validation plan

### T1: Project skeleton and infrastructure
- ✓ `docker compose up` starts PostgreSQL 19 with pgvector and the API; `/health` returns 200
- ✓ `alembic upgrade head` on an empty DB succeeds; `vector` and `unaccent` extensions present; `polish` text search configuration available
- ✓ CI green: Ruff, mypy strict, pytest against real Postgres

### T2: Ingest pipeline
- ✓ Ingesting a fixture site twice creates no duplicate documents or chunks; the second run marks zero chunks as changed
- ✓ `robots.txt` disallow respected (test with a fixture)
- ✓ Chunks carry heading path; nav, footer and repeated CTA chunks are flagged as boilerplate on fixture pages
- ✓ `canonical` and `meta robots` stored per document

### T3: Eval harness and golden sets
- ✓ Golden sets stored as JSONL with provenance; ≥ 60 graded queries, ≥ 15 per stratum
- ✓ Link holdout built with masked queries; unmasked condition available as upper bound
- ✓ Every metric printed with N and 95% bootstrap CI; paired randomization test implemented and tested
- ✓ Baseline JSON committed; CI fails on an injected regression (tested); CI makes no paid API calls
- ✓ No private Search Console metrics and no competitor text in the repo (checked by review)
- ✓ Independent subagent review and human spot check of the golden sets done

### T4: Lexical retrieval — Polish full-text search
- ✓ ADR 0002 compares configurations (a)–(c) — and (d) if triggered — per stratum with CIs
- ✓ ADR 0002 lists stemmer failure modes with examples from the fixture corpus
- ✓ OR-query construction for paragraph inputs covered by tests

### T5: Embedding providers and dense retrieval spike
- ✓ ≥ 2 providers implemented behind the protocol, switchable by config
- ✓ ADR 0001 contains recall / MRR / nDCG with CIs on the domain golden set and the public benchmark task, plus throughput, memory and cost for each candidate
- ✓ Licence of the benchmark task recorded in ADR 0001
- ✓ Result against the best lexical configuration reported as measured

### T6: Hybrid fusion and search API
- ✓ Hybrid reported against both single retrievers with a paired test; the shipped default is the best measured
- ✓ `/search` exposes per-retriever scores and ranks
- ✓ p95 search latency recorded on the public benchmark corpus

### T7: Internal link suggestions
- ✓ Masked link-holdout recall@5 reported with CI against the lexical OR and popularity baselines; unmasked reported as upper bound
- ✓ Precision@5 on 30 hand-rated suggestions recorded
- ✓ No suggestion targets self, an already-linked page, a boilerplate chunk or a non-indexable page (property test)

### T8: MCP server
- ✓ Integration test lists the tools of the current release and calls each successfully against the fixture DB
- ✓ Works from Claude Code with a documented config snippet

### T9: Tracing (OpenTelemetry)
- ✓ One search request produces a trace with lexical, dense and fusion spans
- ✓ Spans contain no chunk text (test)

### T10: Showcase documentation and v0.1.0
- ✓ Fresh clone → quickstart works on a public site in under 15 minutes
- ✓ README eval table matches the latest committed baseline, with N and CIs
- ✓ Tag `v0.1.0` pushed

### T11: LLM cost tracking and spend guard
- ✓ Tokens and cost stored per brief; price table carries source and date
- ✓ Spend guard blocks requests when exceeded (tested)

### T12: Grounded brief generator
- ✓ Search Console import idempotent
- ✓ Output parsed into the Pydantic schema; zero unparsed responses on the eval set
- ✓ Refusal and `max_tokens` stop reasons handled explicitly
- ✓ Brief evals (a)–(c) recorded per run; judge–human κ on ≥ 30 pairs; validation failure rate ≤ 10%
- ✓ One brief produces a trace with retrieval, embedding and Claude spans
- ✓ README updated; tag `v0.2.0`

### T13: Keyword cannibalization detection
- ✓ Data audit recorded before implementation
- ✓ Precision on ≥ 30 hand-labelled candidate pairs reported with N; thresholds documented in ADR 0003
- ✓ Each finding includes evidence rows and a suggested action
- ✓ README updated; tag `v0.3.0`

### T14: Consumer integrations
- ✓ Dashboard job calls the API with timeouts/retries and degrades gracefully when it's down
- ✓ Content skill uses MCP tools in a real writing session

## Trade-offs accepted

- **Postgres + pgvector over a dedicated vector database** — one datastore, SQL filters and joins, familiar ops; accepted scale ceiling far above a handful of sites.
- **PostgreSQL 19 as a hard requirement** — the built-in Polish stemmer is the lexical baseline; self-hosted on the target VPS, so managed-Postgres version support does not matter.
- **Small domain corpus plus one public benchmark task** — domain numbers carry wide confidence intervals; model and configuration choices lean on the benchmark where the domain tier lacks power, and every number is reported with N and CI.
- **RRF fusion over a learned reranker** — no training data; RRF needs no tuning; reranker becomes an experiment once evals exist.
- **Hand-graded relevance with Search Console as pre-fill** — the click page reflects Google's ranking, not topical relevance; grading by hand costs labelling hours but removes the bias towards lexical matches.
- **Capability releases (v0.1 → v0.3)** — the first public tag ships retrieval, evals, links and MCP; cost per brief and LLM tracing arrive in v0.2.
- **Static HTML only** — every target site is statically generated; JS rendering would add a browser dependency for no current gain.
- **Chunk-id citations validated in code over native API citations** — native citations can't be combined with structured outputs; code validation covers citation validity, and citation support is measured by a judge calibrated against human labels.
- **Judge defaults to the generator model** — self-preference risk is stated next to absolute scores and mitigated by κ against human labels and the pairwise design.
- **Competitor text never in the repo** — competitor coverage evals are not reproducible from the repo alone; recorded content hashes detect drift between runs.
- **MCP over stdio only** — single-operator use; remote transport adds auth work with no current consumer.
- **Synchronous CLI ingest instead of a job queue** — hundreds to low thousands of pages; the consuming dashboard already owns scheduling.

## Estimate

Estimates are focused hours, calibrated after v0.1.0.

| Task | Scope | Estimate |
|---|---|---|
| T1 | Skeleton, compose (PG19 + pgvector), Alembic, CI | 5 h |
| T2 | Ingest: sitemap, fetch, extract (incl. canonical, meta robots), chunk, idempotency, boilerplate flag | 9 h |
| T3 | Eval harness, stratified golden sets, link holdout, bootstrap CIs, CI gate | 15 h |
| T4 | Lexical retrieval, Polish FTS configurations + ADR 0002 | 4 h |
| T5 | Embedding providers + dense spike (domain + benchmark task) + ADR 0001 | 9 h |
| T6 | RRF fusion + `/search` | 3 h |
| T7 | Internal link suggestions + masked-holdout evaluation + hand rating | 6 h |
| T8 | MCP server + integration tests | 4 h |
| T9 | OpenTelemetry tracing | 1.5 h |
| T10 | README, architecture doc, v0.1.0 | 3 h |
| T11 | Cost tracking, spend guard | 3 h |
| T12 | Search Console import + grounded brief generator + validation + brief evals + v0.2.0 | 15 h |
| T13 | Data audit + cannibalization detection + v0.3.0 | 7 h |
| T14 | Consumer integrations (private repos) | 5 h |

v0.1.0 (T1–T10) ≈ 60 h; v0.2.0 (T11–T12) ≈ 18 h; v0.3.0 (T13) ≈ 7 h; T14 ≈ 5 h. Total ≈ 90 h; margin +20% → **~108 h** (v0.1.0 alone ≈ 72 h with margin). Session split follows the releases: v0.1.0 (T1–T10, several sessions), v0.2.0 (T11–T12), v0.3.0 (T13), integrations (T14).

## Open questions for implementation session

- Embedding model: local open-weight vs hosted API — decided by T5 measurements (quality, memory on the VPS, cost).
- Public benchmark task: which PIRB / BEIR-PL task — licence permits use and its corpus can be embedded on the available hardware in reasonable time (T5).
- Lexical configuration (a)–(d) — decided by T4 measurements.
- Tracing backend: Langfuse Cloud vs self-hosted vs another OTLP backend; resource cost of self-hosting on the target VPS (T9).
- Judge model for brief evals: `claude-opus-5-5` by default; a cheaper current-generation judge only if the author chooses it after seeing measured agreement and cost (T12).
- Search Console data source: export from the dashboard's database vs direct API access (T12).
- Deployment: same VPS as the dashboard — memory budget if a local embedding model is chosen; PostgreSQL 19 on the VPS.
- Python version (current stable at T1 start).
- Whether a critique-and-revise loop (possibly LangGraph) earns its cost on the brief evals — post-MVP.

### Resolved during spec review (2026-12-24)

- **Fixture corpus:** the operator's two live sites — one owned, one published with its owner's written consent (recorded outside the repo). Competitor pages are never committed.
- **Search Console in the repo:** query texts may be committed only for properties whose owner agreed to it, after manual review and without metrics; everything else stays in `evals/private/`.
- **First public tag:** v0.1.0 = retrieval + evals + internal links + MCP + tracing; briefs and cost in v0.2.0; cannibalization in v0.3.0.
- **Public benchmark tier:** one small PIRB / BEIR-PL task, used in T4–T6 for selection, not committed and not in CI.
- **Lexical baseline:** PostgreSQL 19 Snowball `polish` (released 2026-11-19), not exact-form matching.

## Related artifacts

- Private SEO dashboard ideation (2026-04-08): cannibalization detection from Search Console data proposed, not built.
- Private SEO dashboard plan, phase 3b (2026-04-08): content-gap analysis noted as unreliable for Polish morphology with naive string matching.
- Independent spec review (2026-12-24, Staff Search & Relevance profile): findings R-01…R-08 applied in this revision.
- PostgreSQL 19 release notes — "Add full text stemmers for Polish and Esperanto": https://www.postgresql.org/docs/19/release-19.html
- pgvector 1.0.0 and the `pgvector/pgvector:pg19` image: https://github.com/pgvector/pgvector
- PIRB — Polish Information Retrieval Benchmark: https://arxiv.org/abs/2402.13350
- Search Console anonymized queries: https://developers.google.com/search/blog/2022/10/performance-data-deep-dive
- Anthropic Python SDK guidance used for this spec: structured outputs via `messages.parse` / `output_config.format`; native citations incompatible with output formats; built-in OpenTelemetry spans with `metadata_only` as the default content mode; server-side refusal fallbacks (not on Batches).
