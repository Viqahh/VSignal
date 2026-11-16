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

## Parallel non-release workstreams (governance exception)

"Scope discipline" above requires implementing **only the active
phase**. That rule assumes one release lineage at a time, and it would
otherwise forbid any work outside it — including work the owner has
explicitly authorized.

A second workstream is therefore permitted **only** when all of the
following hold:

1. the owner has authorized it explicitly, by name;
2. it is recorded in `CURRENT_PHASE.md` as a parallel **non-release**
   workstream, with its own phase prompt in `prompts/`;
3. it does not advance, block, re-open, or claim acceptance of the
   active release lineage, and does not alter any accepted phase's
   acceptance status;
4. any contract change it makes is versioned and strictly additive, so
   the accepted contract stays valid and replayable;
5. it stops after local implementation and local verification — push,
   merge, release, and deployment stay with the owner.

Anything failing one of these conditions is out of scope: stop and
report the conflict, exactly as the "Mandatory reading order" section
requires.

**Currently authorized parallel workstream:** A2C — Chart Review
Interpretation v0.2 (2026-11-16), see
`prompts/OPTION_A_A2C_CHART_REVIEW_INTERPRETATION_PROMPT.md`.
