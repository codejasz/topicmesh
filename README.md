# topicmesh

Semantic index for a website, its competitors and its Search Console queries — answering four everyday SEO questions with retrieval instead of string matching:

- **Which of my pages already covers this topic?**
- **Which pages compete for the same queries?** (keyword cannibalization)
- **Where should I add internal links?**
- **What should a new article cover?** (content briefs grounded in retrieved sources; citation ids validated in code, citation support measured)

Built with Polish in mind, where seven grammatical cases make exact-match comparison unreliable.

## Status

**Design phase — there is nothing to run yet.** The MVP specification is in [`docs/plans/active/mvp-semantic-core/spec.md`](docs/plans/active/mvp-semantic-core/spec.md). Evaluation results will be published here as they are measured, including where a technique did not help.

## Planned stack

Python · FastAPI · Pydantic · SQLAlchemy 2.0 + Alembic · PostgreSQL + pgvector (hybrid dense + full-text retrieval) · Claude API (structured outputs) · MCP server · OpenTelemetry tracing · pytest + eval suite in CI

## License

[MIT](LICENSE)
