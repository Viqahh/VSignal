# VSignal — Phase 1 Claude Code Prompt

Use **Ponytail FULL**.

You are implementing **Phase 1 — Project Foundation** for VSignal.

## Mandatory context

Before coding:

1. Read `CLAUDE.md`.
2. Read `docs/RESEARCH_AND_SYSTEM_SPEC.md`.
3. Read `CURRENT_PHASE.md`.
4. Confirm that the active phase is Phase 1.

The master specification is the source of truth.

If this prompt conflicts with the master specification, stop and report the conflict instead of guessing.

---

## Phase objective

Create the minimum reliable project foundation required for later VSignal phases.

This phase is infrastructure only.

Do **not** implement:

- Binance integration,
- market-data fetching,
- candle schemas beyond generic placeholders needed for compilation,
- technical indicators,
- BUY/SELL/NO_TRADE logic,
- Entry/SL/TP logic,
- backtesting,
- ML,
- OpenAI/Claude/Gemini integrations,
- chart vision,
- daily signal scanner,
- authentication,
- subscriptions,
- broker/exchange trading,
- speculative production infrastructure.

---

## Required repository shape

Create only the directories required by working code.

Target direction:

```text
vsignal/
├── apps/
│   └── web/
├── services/
│   └── engine/
├── docs/
├── prompts/
├── .github/
│   └── workflows/
├── .env.example
├── .gitignore
├── README.md
├── CLAUDE.md
├── AGENTS.md
└── CURRENT_PHASE.md
```

Do not create empty future-phase module trees merely to match diagrams in the specification.

---

## Web application

Create a minimal Next.js + TypeScript application under:

```text
apps/web
```

Requirements:

- use the current stable Next.js version compatible with the environment,
- TypeScript enabled,
- App Router,
- simple root page identifying the project as VSignal,
- no product dashboard yet,
- no mock trading data,
- no signal UI,
- no unnecessary component library,
- no state-management library unless framework-native state is insufficient,
- lint/typecheck/build scripts must work.

Keep UI intentionally minimal.

---

## Engine

Create a Python 3.12+ FastAPI service under:

```text
services/engine
```

Requirements:

- FastAPI application,
- `GET /health`,
- response should be deterministic JSON similar to:

```json
{
  "status": "ok",
  "service": "vsignal-engine"
}
```

- Pydantic settings/configuration,
- PostgreSQL connection configuration,
- no business tables required yet,
- no market logic,
- no AI libraries,
- pytest setup,
- health endpoint test,
- configuration test where useful.

Use `uv` if practical in the current environment.

Avoid adding dependencies not needed for Phase 1.

---

## Database configuration

Prepare PostgreSQL configuration only.

Requirements:

- server-side `DATABASE_URL`,
- `.env.example`,
- no real credentials,
- no committed secrets,
- startup should provide a clear failure mode if database configuration is required for an operation,
- health endpoint should not falsely imply database health unless it actually checks it.

Do not add TimescaleDB, Redis, queues, or migration complexity unless a minimal migration tool is necessary for the foundation.

If no database tables are needed in Phase 1, do not invent them.

---

## Root developer experience

Provide simple commands/documentation for:

- installing web dependencies,
- running web dev server,
- running web lint/typecheck/build,
- installing engine dependencies,
- running FastAPI,
- running pytest.

Avoid a large orchestration framework.

A small root script/Makefile is acceptable only if it materially simplifies normal commands.

---

## CI

Add a minimal GitHub Actions workflow.

It should validate at least:

### Web

- dependency install,
- lint,
- typecheck,
- build.

### Engine

- dependency install,
- pytest.

Pin or use reasonable stable action versions.

Do not add deployment.

---

## Environment files

Create `.env.example` with placeholders only.

Potential Phase 1 variable:

```text
DATABASE_URL=
```

Do not add OpenAI, Binance, Twelve Data, or other future API keys yet.

---

## Git hygiene

Create/update `.gitignore` for:

- Node artifacts,
- Next.js build output,
- Python virtual environments,
- Python caches,
- coverage output,
- environment files except `.env.example`,
- IDE/OS noise where appropriate.

Do not ignore documentation or lockfiles that should be committed.

---

## Tests and validation

Before declaring Phase 1 complete, run the relevant checks.

Minimum expected checks:

### Web

```text
lint
typecheck
build
```

### Engine

```text
pytest
```

Also verify the FastAPI app imports successfully.

If a command cannot run because of an environment limitation, explain exactly why and do not mark it as passed.

---

## Acceptance criteria

Phase 1 is complete only if:

- Next.js app exists and builds,
- FastAPI app exists,
- `/health` returns the expected response,
- Python tests pass,
- TypeScript typecheck passes,
- web lint passes,
- web build passes,
- PostgreSQL configuration is documented,
- `.env.example` contains no secrets,
- GitHub Actions CI exists,
- no future-phase trading functionality was implemented,
- repository documentation explains how to run the project.

---

## Required final report

At completion, provide a concise implementation report with:

### Files changed

List created/modified files.

### Commands run

List the actual commands.

### Validation

For each check:

```text
PASS / FAIL / NOT RUN
```

### Scope check

Explicitly confirm whether any Phase 2+ functionality was implemented.

Expected answer:

```text
No Phase 2+ functionality was implemented.
```

If that statement is not true, explain why.

### Unresolved issues

List only real remaining issues.

Do not propose future features unless they block Phase 1.
