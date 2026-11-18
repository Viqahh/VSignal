# Agent Instructions — VSignal

This repository is phase-gated.

## Permanent integration rules

- Maintain one canonical workflow, engine, web UI, email/password authentication, scheduler, device-bound MT5 agent, and trading pipeline. Reuse existing implementations; do not create a competing runtime or owner-token path.
- Claude and Codex work sequentially from the same canonical integration lineage. Preserve newer main changes and uncommitted work before integrating.
- Use one master prompt per phase. Implement, integrate, fix, test complete user journeys, and commit autonomously. Repeat accepted work only for a concrete regression risk.
- Keep `BROKER_VERIFIED` as a monitoring verdict. Broker-first Demo entry requires a separate current, account-bound execution approval; never relabel it `VERIFIED`.
- Auto-execution defaults off and the kill switch defaults on. Demo order sending, send-enabled EA installation and autonomous Demo execution each require their own owner authorization.

## Source of truth

- `docs/RESEARCH_AND_SYSTEM_SPEC.md`

## Current task

- `CURRENT_PHASE.md`

## Project documentation

- `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md`
- `docs/DEVELOPMENT.md`, `docs/TESTING_STRATEGY.md`, `docs/SECURITY.md`
- `docs/DATA_SOURCES.md`, `docs/SIGNAL_SPEC.md`, `docs/BACKTEST_METHOD.md`

These describe the current repository state. Future functionality in them is
marked planned, not implemented. If a doc conflicts with the master
specification, the specification wins — report the conflict.

## Review priorities

When reviewing VSignal, prioritize:

1. correctness,
2. scope discipline,
3. numerical integrity,
4. data integrity,
5. security,
6. tests,
7. reproducibility,
8. simplicity.

Flag:

- lookahead bias,
- stale-data acceptance,
- non-deterministic calculations where deterministic code is expected,
- silent numeric coercion,
- unsupported assumptions,
- hidden failure paths,
- overengineering,
- implementation of future phases,
- tests that merely mirror the implementation instead of checking behavior.

Do not recommend complexity without a concrete current requirement.
