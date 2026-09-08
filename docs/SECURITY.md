# VSignal Security

Full security notes: [`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md)
§26. This file lists the rules in force now and what is deferred.

## In force (Phases 1–2)

- **Secrets are server-side only.** No secret is ever referenced from Next.js
  client code. The engine reads configuration from the environment
  (`services/engine/app/config.py`).
- **`.env` files are not committed.** `.gitignore` excludes `.env` and `.env.*`
  except `.env.example`.
- **`.env.example` contains placeholders only** — `DATABASE_URL=` (empty) and a
  commented-out optional `BINANCE_BASE_URL` override. No keys or secrets.
- **No private Binance / exchange trading credentials.** The market-data layer
  calls only `GET /api/v3/klines` on the Binance Spot **public** REST API — no
  API key, no `BINANCE_API_KEY`/`BINANCE_SECRET_KEY`, no account/private
  endpoints, no order access (spec §26.2; Phase 2 prompt §3, §19).
- **Upstream payloads are not logged by default.** Binance responses are parsed
  and discarded; errors carry a short internal message, never the raw body.
- **No LLM/provider API keys anywhere yet** — no Gemini, OpenAI, Anthropic, or
  Twelve Data keys are present in the repo or `.env.example`. The initial LLM /
  vision provider is the Gemini API, but `GEMINI_API_KEY` is added only in the
  phase that integrates it (Phase 9), server-side — not in Phase 1. OpenAI is a
  possible future alternative and its key is not added now either.
- **No raw authorization headers or secrets in logs.** Operational logging
  records only reproducibility metadata (spec §26.5).
- **Dependency hygiene.** Dependencies are pinned by lockfile (`pnpm-lock.yaml`)
  and version-bounded in `pyproject.toml`; only what each phase needs is added.

## Deferred (later phases, not built yet)

- **Chart-upload validation** — MIME type, extension, size, dimensions, decode
  success; client file names not trusted; no indefinite image retention
  (spec §26.3). Added with Phase 10.
- **Rate limiting** — on signal generation, chart upload, and LLM-backed
  endpoints, before any public deployment (spec §26.4). Added with Phase 14/17.
- **Authentication / authorization** — not in Phase 1. Added only when a measured
  production requirement exists (spec §32 Phase 17). Do not overbuild auth now.

## Reporting

This is a private research repository. Report suspected secret exposure or a
vulnerability to the repository owner directly.
