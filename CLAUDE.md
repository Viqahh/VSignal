# Claude Code Instructions — VSignal

## Mandatory reading order

Before modifying the repository:

1. Read `docs/RESEARCH_AND_SYSTEM_SPEC.md`.
2. Read `CURRENT_PHASE.md`.
3. Read the phase prompt referenced by `CURRENT_PHASE.md`.

Treat `docs/RESEARCH_AND_SYSTEM_SPEC.md` as the project source of truth.

If the active phase prompt conflicts with the master specification, do not guess. Stop and report the conflict.

## Coding policy

Use **Ponytail FULL**.

The goal is lean implementation, not reduced correctness.

Prefer:

- existing functionality,
- native framework capabilities,
- small modules,
- explicit logic,
- minimal dependencies,
- direct solutions,
- deterministic behavior,
- tests around important behavior.

Avoid:

- speculative abstractions,
- premature microservices,
- wrapper layers with no current purpose,
- generic factories for a single implementation,
- future-phase code,
- dependencies that duplicate standard capabilities,
- broad refactors unrelated to the active phase.

Do not simplify away:

- validation,
- numerical correctness,
- security,
- error handling,
- type safety,
- tests,
- data-integrity checks,
- auditability,
- backtest leakage safeguards.

## Scope discipline

Implement **only the active phase**.

Do not implement later features merely because they are described in the master specification.

Do not silently redesign the architecture.

Do not add market-data, indicators, signal logic, ML, LLM, chart analysis, or production infrastructure before their designated phases.

## Before coding

Inspect the repository first.

Report briefly:

- current repository state,
- files relevant to the task,
- assumptions that materially affect implementation.

Then implement.

Do not spend tokens writing long plans for trivial work.

## Completion requirements

At the end of a phase:

1. Run all required tests.
2. Run lint/typecheck/build checks where applicable.
3. Report:
   - files changed,
   - commands run,
   - checks passed,
   - checks failed,
   - unresolved issues,
   - anything intentionally not implemented because it belongs to a later phase.

Never claim success if required checks were not run.
