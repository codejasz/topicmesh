# topicmesh — MVP: semantic core for site content, queries and competitors

> **Master plan:** TBD post-spec approval (plan-creator)
> **Previous phase:** none — new project
> **Created:** 2026-12-23

## Problem

Small-site SEO work keeps asking the same four questions, and the tools at hand answer them with string matching:

1. *Which of my pages already covers this topic?* — needed before writing anything new.
2. *Which pages compete for the same queries?* (keyword cannibalization) — visible in Search Console data, but only if queries are grouped by meaning, not by exact text.
3. *Where should I add internal links?* — today done by memory and grep.
4. *What should a new article cover that my site and competitors don't?* — today an LLM writes a content brief from a prompt, without retrieving the site's actual content, so the brief can't be checked against sources, its quality isn't measured, and its cost isn't tracked.

String matching fails hardest on Polish: seven grammatical cases turn one keyword into a dozen surface forms, so "same topic" and "same query" are invisible to exact-match comparison. A private SEO dashboard that the author maintains already hit this wall (content-gap analysis by heading comparison was flagged as unreliable for Polish morphology) and has cannibalization detection on its roadmap but not built.

topicmesh is a small, self-hostable Python service that builds a semantic index of a site, its competitors' pages and its Search Console queries, and answers those four questions through a REST API, a CLI and an MCP server — with retrieval and generation quality measured by evals in CI, and LLM cost visible per request.

## Out of scope (this MVP)

- **Rank tracking, backlinks, Core Web Vitals** — the consuming SEO dashboard already does these.
- **Web UI / multi-tenant SaaS** — API, CLI and MCP only; one operator, a handful of sites.
- **JavaScript-rendered pages** — static HTML fetch only; every target site is statically generated.
- **Automatic publishing of content** — briefs are drafts for a human writer; nothing is committed to a site.
- **Fine-tuning or training models** — off-the-shelf embedding models and Claude only.
- **LangGraph / agentic brief workflow** — only if a critique-and-revise loop measurably beats a single grounded call on the brief evals (post-MVP decision, see Open questions).
- **Learned reranker** — no labeled data to train one; a cross-encoder reranker is a post-MVP experiment gated on eval gains.
- **Languages beyond Polish and English in evals** — the design is multilingual, the golden sets are not.

## Architecture (MVP scope)

```
  sitemap.xml ─┐
  page HTML  ──┼──► Ingest (discover → fetch → extract → chunk → hash)
  GSC rows   ──┘          │
                          ▼
              ┌────────────────────────────────────────────┐
              │ PostgreSQL + pgvector                      │
              │ sites · documents · chunks · embeddings    │
              │ links · gsc_queries · runs (cost, latency) │
              └────────────────────────────────────────────┘
                          │
                          ▼
        Hybrid retrieval: dense (pgvector) + lexical (Postgres FTS)
                    fused with Reciprocal Rank Fusion
               │                 │                     │
     Internal-link       Cannibalization        Grounded brief
     suggestions         detection              generator
     (no LLM)            (no LLM)               (Claude API, structured output,
               │                 │               chunk-id citations, validated)
               └────────┬────────┴─────────────────────┘
                        ▼
          FastAPI (REST)    MCP server (stdio)    CLI (typer)
                │                  │
     SEO dashboard worker    Claude Code skills (content writing)

  Evals: golden sets → retrieval metrics + brief checks → CI regression gate
  Tracing: OpenTelemetry spans (Anthropic SDK + own spans) → OTLP backend (e.g. Langfuse)
```

## Components — detail

### 1. Project skeleton and infrastructure

- **Path:** repo root, `src/topicmesh/`, `migrations/`, `tests/`, `.github/workflows/ci.yml`, `docker-compose.yml`, `Dockerfile`
- **How invoked:** `docker compose up` (Postgres with pgvector + API), `uv run pytest`, `uv run alembic upgrade head`
- **Inputs:** env config via `pydantic-settings` (`DATABASE_URL`, embedding provider settings, `ANTHROPIC_API_KEY`)
- **Procedure:**
  1. `uv` project, `src/` layout, Python version pinned in `.python-version` (current stable, checked at start).
  2. FastAPI app factory, `/health` endpoint, structured logging.
  3. SQLAlchemy 2.0 (async, `asyncpg`) + Alembic; first migration enables the `vector` extension.
  4. pytest with a real Postgres in tests (testcontainers or the compose service) — no SQLite stand-in for vector queries.
  5. Ruff (lint + format) and mypy in strict mode; CI runs lint, types, tests on push and PR.
- **Anti-patterns:** mocking the database in tests that exercise SQL or vector queries; config read from `os.environ` scattered across modules.
- **Red flags — STOP:** pgvector extension not available in the chosen Postgres image → fix the image before writing models.

### 2. Ingest pipeline

- **Path:** `src/topicmesh/ingest/` (`sitemap.py`, `fetch.py`, `extract.py`, `chunk.py`), CLI `topicmesh ingest <site>`
- **How invoked:** CLI or `POST /sites/{id}/ingest`
- **Inputs:** site root URL (sitemap discovered from `robots.txt` or `/sitemap.xml`), site role (`own` / `competitor`)
- **Procedure:**
  1. Discover URLs from sitemap(s); respect `robots.txt`; polite rate limit and a fixed User-Agent.
  2. Fetch with `httpx` (async, bounded concurrency); store status, final URL, fetched-at.
  3. Extract main content and structure (title, meta description, H1–H3, body text, outgoing internal links with anchor text). Library choice made in this task (candidates: a main-content extractor vs. targeted selectors per site generator); record the choice in an ADR.
  4. Chunk by heading sections with a token cap and small overlap; keep heading path as chunk metadata.
  5. Content hash per document and chunk → re-ingest is idempotent and only re-embeds changed chunks.
- **Anti-patterns:** fixed-size chunking that cuts through headings; storing raw HTML as the retrieval unit; re-embedding unchanged content.
- **Red flags — STOP:** a site disallows crawling in `robots.txt` → skip it, don't work around it.

### 3. Embedding providers and model-selection spike

- **Path:** `src/topicmesh/embeddings/` (`base.py` protocol, `providers/*.py`)
- **How invoked:** internal; provider chosen by config
- **Inputs:** list of texts; model id; batch size
- **Procedure:**
  1. `Embedder` protocol: `embed_documents`, `embed_query`, `dimension`, `model_id`.
  2. Implement 2–3 candidates spanning local open-weight multilingual models and hosted embedding APIs. The exact candidates and their current versions are verified at the start of the task, not assumed.
  3. Run the retrieval golden set (component 5) for each candidate; record recall@k, MRR, embedding throughput, cost per 1k chunks, and memory footprint on the target VPS.
  4. Pick the default by measured quality first, then cost and operability; write the decision as an ADR with the numbers.
  5. Embeddings table keyed by `(chunk_id, model_id)` so models can coexist during comparison.
- **Anti-patterns:** choosing a model from a leaderboard without running the project's own golden set; mixing vectors from different models in one index.
- **Red flags — STOP:** no candidate beats the lexical-only baseline on the golden set → the golden set or chunking is wrong; fix that before going further.

### 4. Hybrid retrieval

- **Path:** `src/topicmesh/retrieval/` (`dense.py`, `lexical.py`, `fusion.py`, `search.py`), `GET /search`
- **How invoked:** API, CLI `topicmesh search`, MCP tool `search_site`
- **Inputs:** query text, site filter, document role filter (`own` / `competitor`), `k`
- **Procedure:**
  1. Dense: pgvector cosine distance with an HNSW index.
  2. Lexical: Postgres full-text search. Polish stemming is not assumed to be built in — the configuration (simple + unaccent, an external dictionary, or sparse vectors from the embedding model) is decided by eval in this task.
  3. Reciprocal Rank Fusion of both lists; return chunks with scores, document URL and heading path.
  4. Search endpoint exposes per-retriever scores for debugging.
- **Anti-patterns:** tuning fusion weights by eyeballing single queries; returning documents without the matching chunk (breaks citations downstream).
- **Red flags — STOP:** hybrid does not beat the better single retriever on the golden set → ship the better single retriever and record why.

### 5. Eval harness and golden sets

- **Path:** `evals/` (`datasets/`, `harness.py`, `metrics.py`, `baselines/*.json`), `.github/workflows/evals.yml`
- **How invoked:** `uv run python -m evals.run --suite retrieval|links|briefs`; CI on PR for the retrieval suite
- **Inputs:** frozen fixture corpus (public pages only — the author's own site and public competitor pages), golden sets
- **Procedure:**
  1. **Query → page set:** Search Console queries paired with the page that earned the clicks (weak labels), plus 30–50 hand-reviewed queries. Stored as JSONL with provenance per row.
  2. **Internal-link holdout set:** existing internal links on own sites; the link is hidden, the anchor's surrounding paragraph is the query, the target page is the expected answer.
  3. Metrics: recall@k, MRR, nDCG@10; deterministic, no LLM involved.
  4. Baseline JSON committed; CI fails when a metric drops beyond a tolerance set after the first measured run.
  5. Brief suite (component 9) runs on demand, not on every PR, because it costs money; its cost per run is printed and recorded.
- **Anti-patterns:** golden sets generated by the same model that is being evaluated, without human review; fixtures containing private Search Console data of third parties.
- **Red flags — STOP:** fixture corpus would need client data to be meaningful → use the author's own site and public pages; private data never enters the repo.

### 6. Internal link suggestions

- **Path:** `src/topicmesh/links/suggest.py`, `GET /pages/{id}/link-suggestions`, MCP tool `suggest_internal_links`
- **How invoked:** API, CLI, MCP
- **Inputs:** source page (URL or id), `k`, minimum score
- **Procedure:**
  1. For each chunk of the source page, retrieve semantically closest chunks on other own pages.
  2. Exclude self, pages already linked from the source, and non-indexable pages.
  3. Aggregate per target page; return target URL, matching source passage (candidate anchor location), target heading, score.
  4. No LLM in the MVP; optional LLM anchor-text phrasing is a later toggle.
- **Anti-patterns:** suggesting links to pages already linked; ranking by page-level similarity only (loses *where* to place the link).
- **Red flags — STOP:** suggestions dominated by boilerplate chunks (nav, footer) → fix extraction in component 2.

### 7. Keyword cannibalization detection

- **Path:** `src/topicmesh/cannibalization/` (`gsc_import.py`, `detect.py`), `GET /sites/{id}/cannibalization`, MCP tool `find_cannibalization`
- **How invoked:** API, CLI, MCP
- **Inputs:** Search Console rows (query, page, clicks, impressions, position, date) imported from CSV/JSON export or the consuming dashboard; date window
- **Procedure:**
  1. Import rows idempotently; embed distinct queries.
  2. Cluster queries by embedding similarity (threshold chosen on a small labeled sample).
  3. Flag clusters where ≥ 2 own pages share impressions in the window; compute impression split and position volatility per page.
  4. Classify each finding by suggested action (consolidate, differentiate, canonicalize, interlink) with the evidence rows attached.
- **Anti-patterns:** exact-string query grouping (the problem this project exists to fix); flagging one-off impressions as cannibalization.
- **Red flags — STOP:** too little Search Console data to find any cluster → report it as a data problem; don't lower thresholds until noise looks like findings.

### 8. MCP server

- **Path:** `src/topicmesh/mcp_server.py`, entry point `topicmesh-mcp`
- **How invoked:** stdio transport from an MCP client (e.g. Claude Code)
- **Inputs:** tool arguments validated by Pydantic models
- **Procedure:**
  1. Official Python MCP SDK (package and version verified at task start).
  2. Tools: `search_site`, `suggest_internal_links`, `find_cannibalization`, `draft_brief` — thin wrappers over the same service layer the REST API uses.
  3. Tool descriptions written for a model reader: what it returns, limits, when not to call it.
  4. Integration test: spawn the server, list tools, call each against the fixture DB.
- **Anti-patterns:** business logic inside MCP handlers; tools that return whole documents instead of ranked chunks with URLs.
- **Red flags — STOP:** a tool needs credentials the MCP client would have to pass in arguments → move them to server-side config.

### 9. Grounded brief generator

- **Path:** `src/topicmesh/briefs/` (`schema.py`, `prompt.py`, `generate.py`, `validate.py`), `POST /briefs`, MCP tool `draft_brief`
- **How invoked:** API, CLI, MCP
- **Inputs:** target topic or keyword, site, optional competitor set
- **Procedure:**
  1. Retrieve: own pages on the topic (to avoid creating a cannibalizing page), competitor chunks (coverage), related Search Console queries.
  2. Generate with the Claude API through the official `anthropic` Python SDK: structured output parsed into a Pydantic model (`client.messages.parse` / `output_config.format`). The brief contains outline, must-cover subtopics, queries to target, internal links to add, and for every claim the ids of the chunks it is based on.
  3. Native API citations are not used here, because they cannot be combined with structured output formats; chunk-id citations are validated in code instead.
  4. Deterministic validation: every cited chunk id exists and was in the retrieved context; every suggested link target is a real own page; the brief's target does not duplicate an existing own page above a similarity threshold.
  5. Model: `claude-opus-5-5` with explicit `effort` (configurable; the default is set from the brief evals, not assumed). Server-side refusal fallbacks enabled on online calls (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`); not available on the Batches API, which eval runs may use.
  6. Brief evals: deterministic checks above + LLM-as-judge with a written rubric (groundedness, coverage vs competitors, actionability). Judge agreement spot-checked by hand on a sample.
- **Anti-patterns:** free-text output parsed with regex; prompts that paste entire pages instead of retrieved chunks; judging with the same prompt that generated the brief.
- **Red flags — STOP:** validation failure rate above a set threshold on the eval set → fix retrieval or the prompt before adding features.

### 10. Observability and cost

- **Path:** `src/topicmesh/observability.py`
- **How invoked:** initialized at app and CLI start
- **Inputs:** OTLP endpoint config (optional; console exporter in dev)
- **Procedure:**
  1. OpenTelemetry tracer provider; the Anthropic Python SDK emits its own spans when given the provider; own spans around retrieval, embedding batches and validation.
  2. Token usage and computed cost per brief stored in a `runs` table and returned in API response metadata.
  3. Hard limits: max retrieved context tokens and `max_tokens` per brief; configurable monthly spend guard that refuses new briefs when exceeded.
  4. Backend: any OTLP-compatible tracing backend; Langfuse is the first target (cloud vs self-hosted decided in this task).
- **Anti-patterns:** logging prompts with third-party personal data to an external backend; cost computed from hardcoded prices without a source and date.
- **Red flags — STOP:** tracing backend requires shipping full page content off-box and the content isn't the author's own → keep content out of spans (metadata-only mode).

### 11. Showcase documentation and v0.1 release

- **Path:** `README.md`, `docs/architecture.md`, `docs/adr/`
- **How invoked:** n/a
- **Procedure:**
  1. README in English: the problem in three sentences, architecture diagram, eval results table with dates and corpus size, quickstart (`docker compose up`, ingest a public site, run a search), design decisions linking ADRs.
  2. Results are reported as measured, including where hybrid or the LLM did not help.
  3. Tag `v0.1.0`, GitHub topics matching the actual code.

### 12. Consumer integrations (in other, private repositories)

- **Path:** SEO dashboard worker (new job type calling the REST API); content-writing Claude Code skill (MCP server configuration)
- **How invoked:** dashboard job queue; Claude Code session
- **Procedure:** HTTP client with timeouts and retries on the dashboard side; MCP server registered for the content skill; both behind a feature flag until evals are green.
- **Red flags — STOP:** an integration needs changes to topicmesh's API shape → change the API here first, with tests, then integrate.

## Data flow

1. Operator registers a site (own or competitor) and runs ingest; URLs come from the sitemap, pages are fetched politely and extracted into documents and heading-based chunks.
2. Changed chunks are embedded with the configured model; vectors and full-text indexes are updated in Postgres.
3. Search Console rows are imported for own sites; distinct queries are embedded.
4. A search request runs dense and lexical retrieval in parallel and fuses them with RRF.
5. Link suggestions reuse retrieval from each chunk of a source page against other own pages, minus existing links.
6. Cannibalization detection clusters queries and finds clusters split across several own pages.
7. A brief request retrieves own pages, competitor chunks and related queries, calls Claude with a structured-output schema, validates citations and links in code, records tokens and cost, and returns the brief.
8. The REST API serves the SEO dashboard; the MCP server serves Claude Code; both call the same service layer.
9. Evals replay golden sets against a frozen fixture corpus in CI and fail the build on regressions.

## Affected paths

**NEW files:**
- `pyproject.toml`, `uv.lock`, `.python-version`, `src/topicmesh/{__init__,config,db,models}.py`, `src/topicmesh/api/` — T1
- `migrations/` (Alembic env + versions) — T1, T2, T6, T7, T10
- `docker-compose.yml`, `Dockerfile`, `.github/workflows/ci.yml` — T1
- `src/topicmesh/ingest/`, `src/topicmesh/cli.py` — T2
- `src/topicmesh/embeddings/`, `docs/adr/0001-embedding-model.md` — T3
- `src/topicmesh/retrieval/`, `docs/adr/0002-lexical-search-polish.md` — T4
- `evals/`, `.github/workflows/evals.yml` — T5
- `src/topicmesh/links/` — T6
- `src/topicmesh/cannibalization/` — T7
- `src/topicmesh/mcp_server.py` — T8
- `src/topicmesh/briefs/` — T9
- `src/topicmesh/observability.py` — T10
- `README.md`, `docs/architecture.md` — T11
- `tests/` mirroring `src/` — every task

**EDIT files:**
- `.gitignore` — T1 (add `.env`, eval outputs, local data)
- consumer repositories (private): SEO dashboard worker and HTTP client; content skill MCP config — T12

## Build order

```
Phase A — foundation and measurement
  T1 skeleton ──► T2 ingest ──► T3 embeddings spike ──► T4 hybrid retrieval
                                   ▲                         │
                                   └──── T5 eval harness ◄───┘   (T5 starts with T2 fixtures,
                                                                  used by T3 and T4)
  GATE A: retrieval baseline committed; chosen embedding model and lexical config
          justified by eval numbers in ADRs.

Phase B — features without LLM generation
  T6 link suggestions ─┐
  T7 cannibalization  ─┼──► T8 MCP server
                       │
  GATE B: link-holdout recall@5 measured and above the lexical-only baseline;
          MCP tools pass integration tests.

Phase C — grounded generation and operability
  T10 observability ──► T9 brief generator ──► T11 docs + v0.1.0
  GATE C: brief validation failure rate and judge scores recorded; cost per brief known.

Phase D — integration
  T12 consumer integrations (behind feature flags)
```

## Validation plan

### T1: Project skeleton and infrastructure
- ✓ `docker compose up` starts Postgres with pgvector and the API; `/health` returns 200
- ✓ `alembic upgrade head` on an empty DB succeeds; `vector` extension present
- ✓ CI green: Ruff, mypy strict, pytest against real Postgres

### T2: Ingest pipeline
- ✓ Ingesting a fixture site twice creates no duplicate documents or chunks; second run embeds nothing
- ✓ `robots.txt` disallow respected (test with a fixture)
- ✓ Chunks carry heading path; nav/footer boilerplate excluded on fixture pages

### T3: Embedding providers and model-selection spike
- ✓ ≥ 2 providers implemented behind the protocol, switchable by config
- ✓ ADR 0001 contains recall@k / MRR / throughput / cost / memory for each candidate
- ✓ Chosen model beats the lexical-only baseline on the golden set

### T4: Hybrid retrieval
- ✓ ADR 0002 documents the Polish lexical configuration with eval numbers
- ✓ Hybrid result reported against both single retrievers; the shipped default is the best measured
- ✓ p95 search latency on the fixture corpus recorded

### T5: Eval harness and golden sets
- ✓ Golden sets stored as JSONL with provenance; ≥ 30 hand-reviewed query rows
- ✓ Baseline JSON committed; CI fails on an injected regression (tested)
- ✓ No private third-party data in `evals/` (checked by review)

### T6: Internal link suggestions
- ✓ Link-holdout recall@5 measured and above the lexical-only baseline
- ✓ No suggestion targets self or an already-linked page (property test)

### T7: Keyword cannibalization detection
- ✓ Import idempotent; clustering threshold chosen on a labeled sample and documented
- ✓ Each finding includes evidence rows and a suggested action

### T8: MCP server
- ✓ Integration test lists four tools and calls each successfully against the fixture DB
- ✓ Works from Claude Code with a documented config snippet

### T9: Grounded brief generator
- ✓ Output parsed into the Pydantic schema; zero unparsed responses on the eval set
- ✓ Validation failure rate and judge scores recorded per run; judge spot-checked by hand
- ✓ Refusal and `max_tokens` stop reasons handled explicitly

### T10: Observability and cost
- ✓ One brief produces a trace with retrieval, embedding and Claude spans
- ✓ Tokens and cost stored per brief; spend guard blocks requests when exceeded (tested)

### T11: Showcase documentation and v0.1.0
- ✓ Fresh clone → quickstart works on a public site in under 15 minutes
- ✓ README eval table matches the latest committed baseline

### T12: Consumer integrations
- ✓ Dashboard job calls the API with timeouts/retries and degrades gracefully when it's down
- ✓ Content skill uses MCP tools in a real writing session

## Trade-offs accepted

- **Postgres + pgvector over a dedicated vector database** — one datastore, SQL filters and joins, familiar ops; accepted scale ceiling far above a handful of sites.
- **RRF fusion over a learned reranker** — no training data; RRF needs no tuning; reranker becomes an experiment once evals exist.
- **Weak labels from Search Console plus a small hand-reviewed set** — cheap scale with known noise, balanced by human-checked rows.
- **Static HTML only** — every target site is statically generated; JS rendering would add a browser dependency for no current gain.
- **Chunk-id citations validated in code over native API citations** — native citations can't be combined with structured outputs; code validation is stricter anyway.
- **MCP over stdio only** — single-operator use; remote transport adds auth work with no current consumer.
- **LLM-as-judge for brief quality** — known biases, mitigated by deterministic checks and human spot checks; cheaper than full human evaluation.
- **Synchronous CLI ingest instead of a job queue** — hundreds to low thousands of pages; the consuming dashboard already owns scheduling.

## Estimate

Estimates are focused hours, calibrated after Phase A.

| Task | Co robimy | Estimate |
|---|---|---|
| T1 | Skeleton, compose, Alembic, CI | 5 h |
| T2 | Ingest: sitemap, fetch, extract, chunk, idempotency | 8 h |
| T3 | Embedding providers + model-selection spike + ADR | 7 h |
| T4 | Hybrid retrieval + Polish lexical config + ADR | 6 h |
| T5 | Eval harness, golden sets, CI gate | 8 h |
| T6 | Internal link suggestions | 4 h |
| T7 | Cannibalization detection | 6 h |
| T8 | MCP server + integration tests | 4 h |
| T9 | Grounded brief generator + validation + brief evals | 10 h |
| T10 | Observability, cost tracking, spend guard | 4 h |
| T11 | README, architecture doc, v0.1.0 | 4 h |
| T12 | Consumer integrations (private repos) | 5 h |

Total 71 h; margin +20% → **~85 h** (≈ 3 focused weeks or 5–6 weeks part-time). Session split follows the phases: A (T1–T5), B (T6–T8), C (T9–T11), D (T12).

## Open questions for implementation session

- Embedding model: local open-weight vs hosted API — decided by T3 measurements (quality, cost, VPS memory).
- Judge model for brief evals: `claude-opus-5-5` by default; a cheaper current-generation judge only if the author chooses it after seeing measured agreement and cost.
- Tracing backend: Langfuse Cloud vs self-hosted vs another OTLP backend; resource cost of self-hosting on the target VPS.
- Polish lexical search configuration (T4).
- Search Console data source: export from the dashboard's database vs direct API access (dashboard sync restored on 2026-12-23, so current data is available either way).
- Deployment: same VPS as the dashboard — memory budget if a local embedding model is chosen.
- Fixture corpus for the public repo: the author's own site plus which public competitor pages, given robots.txt and copyright (store chunks for analysis; don't republish text in the README).
- Python version (current stable at T1 start).
- Whether a critique-and-revise loop (possibly LangGraph) earns its cost on the brief evals — post-MVP.

## Related artifacts

- Private SEO dashboard ideation (2026-04-08): cannibalization detection from Search Console data proposed, not built.
- Private SEO dashboard plan, phase 3b (2026-04-08): content-gap analysis noted as unreliable for Polish morphology with naive string matching.
- Anthropic Python SDK guidance used for this spec: structured outputs via `messages.parse` / `output_config.format`; native citations incompatible with output formats; built-in OpenTelemetry spans; server-side refusal fallbacks (not on Batches).
