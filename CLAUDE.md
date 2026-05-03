# SAS Flow Diagram Agent — CLAUDE.md

## Project overview

Production FastAPI service that converts SAS programs, BRDs, and plain-English
job descriptions into standardised ASCII flow diagrams. Used by Credit Risk,
AML, and IFRS 9 teams in a regulated banking environment.

## Model strategy

| Flag | Model | Use case |
|---|---|---|
| default | `claude-opus-4-6` | Standard jobs, supports `temperature=0` |
| `use_bulk_model=true` | `claude-sonnet-4-6` | Batch migration throughput |
| `use_complex_model=true` | `claude-opus-4-7` | Ambiguous or very long SAS programs |

**`claude-opus-4-7` does not accept a `temperature` parameter** — the
orchestrator uses `thinking: {"type": "adaptive"}` instead. Never add
`temperature` to a 4.7 call; it causes a 400 error.

## Prompt caching

The system prompt is large (>4096 tokens) and wrapped with
`cache_control: {"type": "ephemeral"}`. After the first request in a
5-minute window, subsequent calls read from the cache (≈90% cost saving).
Always keep the system prompt text stable — any change invalidates the cache.

## Diagram format rules (non-negotiable)

- Exactly 6 boxes per diagram
- Border: `+---------------------------+` (29 chars wide inside)
- Arrow connector: 12 spaces + `|`, then 12 spaces + `v`
- FUNCTIONAL mode: zero SAS keywords, zero library references, zero code syntax
- TECHNICAL mode: exact SAS identifiers from source

## Running locally

```bash
cp .env.example .env
# Edit .env — set ANTHROPIC_API_KEY and API_KEYS
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

## Running tests

```bash
pytest -v
```

Tests mock the Anthropic client — no real API calls needed.

## Adding to the knowledge base

RAG context is injected from `knowledge/` JSON files. To add new glossary
terms or LIBNAME aliases, edit:

- `knowledge/business_glossary.json` — domain terms and regulatory frameworks
- `knowledge/libname_mappings.json` — standard LIBNAME alias descriptions
- `knowledge/regulatory_templates.json` — regulatory report templates

No code changes required — the knowledge base is loaded at import time.

## Audit log

Every request is written to SQLite (`audit.db`) with:
- SHA-256 input hash (reproducibility proof)
- Token counts (cost tracking)
- Cache hit/miss stats
- Validation pass/fail

Query: `sqlite3 audit.db "SELECT job_name, input_hash, model_used, input_tokens, cache_read_tokens FROM audit_log ORDER BY id DESC LIMIT 20;"`

## Key files

| File | Purpose |
|---|---|
| `app/agent/orchestrator.py` | Core LLM call + validation retry loop |
| `app/agent/system_prompt.py` | Master system prompt (cached) |
| `app/agent/templates.py` | ASCII reference templates |
| `app/validation/diagram_validator.py` | Structural checks on LLM output |
| `app/preprocessing/sas_parser.py` | Static SAS code analysis |
| `app/rag/retriever.py` | RAG context builder |
| `app/audit/store.py` | Async SQLite audit log |
| `app/main.py` | FastAPI app factory |
