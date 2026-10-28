# A12D — Integration, hardening and closeout: evidence report

**Status:** `IMPLEMENTED / INDEPENDENT ACCEPTANCE PENDING`.
**Branch:** `a12d-integration-hardening`, from `origin/main` at
`3071504e83d42632fff707071cba8a63c53e317e`.
**Accepted predecessors:** A12B merge `76bb5ec`, A12C merge `3071504`,
both confirmed ancestors of `origin/main`.

A12D adds **no feature**. It proves what A12B and A12C already built,
against real artifacts rather than fixtures, and records honestly what
could not be proved.

Every result below is one of **PASS**, **FAIL** or **NOT_RUN**.
`NOT_RUN` means the check could not execute here and is **not** a pass;
fixture coverage is never reported as authentic integration.

---

## 1. Environment

| Item | Value |
|---|---|
| Engine tests | local venv, `pytest` + `ruff` |
| Database | disposable PostgreSQL 16 container, `127.0.0.1:55031`, created and destroyed for this run |
| Sealed A10B5 report | mounted read-only at `/Users/viqahhh/VSignal-data/a10b5-production-v04/report.json` |
| Outbound provider requests | **zero** — no test contacts a provider |
| Production databases touched | **none** |
| Retained smoke evidence touched | **none** |
| Analytics gates enabled anywhere public | **none** |

The sealed report is **outside the repository and stays there**. It was
read in place; nothing copied it, regenerated it, or committed any value
derived from it.

---

## 2. Historical integration — against the authentic artifact

New suite: `services/engine/tests/test_a12d_integration.py` (11 tests,
all through the **mounted HTTP router**, not the pure functions A12B
already covered).

| Check | Result | Evidence |
|---|---|---|
| Report present and readable | **PASS** | 7,372,048 bytes at the mounted path |
| File SHA-256 matches the accepted identity | **PASS** | `6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c`, recomputed from the bytes on disk and compared with both the response's `report_file_sha256` and the pinned constant |
| Internal report hash matches | **PASS** | `bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973`, recomputed from the canonical `core` encoding |
| Fixed window `[2022-01-01, 2025-01-01)` | **PASS** | response `window` equals the artifact's own `evaluation_window_start`/`_end` |
| Policy versions come from the artifact | **PASS** | `dataset_version`, `aggregation_contract_version`, `outcome_policy_version` each equal the artifact's |
| Each target population publishes the report's own metrics | **PASS** | TP1/TP2/TP3/PRIMARY: every rate's value, numerator and denominator, and the whole `target_counts` map, equal the report's — the endpoint carries A10's numbers and computes none |
| TP-vs-SL never published without Resolution Rate | **PASS** | walked over 7 real dimensions and every published row |
| Suppressed ⇒ no value, on every real cell | **PASS** | same walk asserts `suppressed == (value is null)` |
| Report missing | **PASS** | 503 `HISTORICAL_EVIDENCE_UNAVAILABLE`, path not named |
| Report unset (deployment default) | **PASS** | same refusal |
| Report truncated | **PASS** | covered by the A12B suite, re-run green |
| Report wrong hash / wrong core digest | **PASS** | A12B suite, re-run green |
| **Report tampered, same length** | **PASS** | one flipped byte deep in the payload ⇒ 503, surface down rather than serving a wrong claim |
| Remote URL as a report path | **PASS** | `https://`, `file://`, `s3://` all refused — the artifact is mounted, never fetched |
| Unpublished slice refused, not assembled | **PASS** | unknown population, unknown dimension, wrong family/asset-class pairing, unknown key, and an asset-class filter combined with another dimension all 400 `INVALID_PERFORMANCE_FILTER` |

---

## 3. Forward integration — against real persisted A11 facts

New suite: `services/engine/tests/forward_tracking/test_a12d_forward_http.py`
(10 tests, mounted HTTP router over a **real PostgreSQL** holding real
A11 rows: SQL snapshot → model validation → resolver replay → disclosure
floor → response model → JSON).

| Check | Result | Evidence |
|---|---|---|
| Disclosable population publishes its own counts | **PASS** | resolved/settled/open come from replay; coverage denominator is candidate opportunities, not signals |
| Provenance and `reference_time` | **PASS** | policy and identity versions pinned; providers equal the distinct `source_provider` of the persisted signals, not a constant; `reference_time` is the read's own UTC clock |
| Target-level identity | **PASS** | TP1/TP2/TP3 answered separately over the same evidence — TP1 hit, TP2 and TP3 still open; a crypto level is rejected for cross-asset and vice versa |
| Pending counted, never rated | **PASS** | 30 `OPEN` ⇒ resolved 0, settled 0, all four target rates `ZERO_DENOMINATOR` with `value: null`; coverage still a genuine figure |
| Genuine zero distinguishable from withheld | **PASS** | 30 settled with no TP ⇒ `0E-12`, `suppressed: false` |
| Below-floor population leaks no counts | **PASS** | 29 candidates ⇒ 403; the body contains no count, instrument, outcome or signal field |
| Empty population refused, not reported as zero | **PASS** | 403, no `0` in the message |
| Narrowing filters closed for a disclosable population too | **PASS** | all seven narrowing parameters 403 — this is a policy, not a size check |
| Breakdown with a hidden row refused whole | **PASS** | 30 BTCUSDT + 3 ETHUSDT: the population is disclosable, the per-instrument breakdown is refused entirely, and `ETHUSDT` appears nowhere — parent minus visible siblings cannot reconstruct the hidden slice |
| Read mutates nothing | **PASS** | row counts identical across three levels and a breakdown |
| Forward never carries historical evidence | **PASS** | no `HISTORICAL_SIMULATED`, `report_hash`, `dataset_version` or A10 window in a forward body |

---

## 4. Backend ↔ frontend contract parity, on real evidence

The web mirrors the engine's response contract in Zod. A fixture proves
the mirror is self-consistent; it cannot prove the mirror matches what
the engine actually emits from the sealed artifact.

**Check:** six real historical responses were produced from the
authentic report through the mounted router — `asset_class`,
`timeframe`, `requested_strategy`, `direction`, `instrument` and `year`,
across TP1, TP2, TP3 and cross-asset PRIMARY — and validated against
`apps/web/lib/contracts/performance.ts`.

**Result: PASS.** All six parsed, covering **26 published rows**,
including the `direction` dimension where Signal Coverage is absent by
design and the NEWS cell that publishes coverage without target metrics.

The captured responses contain real A10B5 figures and were therefore
written to a scratchpad outside the repository and discarded. **No
historical metric is committed to Git by A12D**, and this check is
recorded as a one-off environment verification rather than a committed
test, because committing it would publish the evidence it validates.

---

## 5. Security and publication boundary

| Check | Result | Evidence |
|---|---|---|
| Engine endpoints default-off and unmounted | **PASS** | A12B `test_default_unmounted`: no `/api/v1/performance` router, and seven path variants (trailing slash, casing, sub-path, query) all 404 |
| Engine gate cannot be set by `.env` | **PASS** | A12B `test_dotenv_cannot_mount_route`, in a subprocess with a `.env` present |
| Exactly two routes exist when enabled | **PASS** | same test asserts the enabled router's route set equals `{forward, historical}` |
| `/performance` is a framework 404 when the web gate is off | **PASS** | web unit suite renders the real page module with the variable unset and observes `notFound()`; no evidence is read before refusing |
| Gate requires exactly `"true"` | **PASS** | `TRUE`, `1`, `yes`, `" true"`, `""` and unset all refuse |
| `.env*` cannot enable the web gate (D201 policy) | **PASS** | `performanceGate.env.test.ts` drives the **real** `@next/env` loader to inject the flag, then asserts the page is still a 404 reading nothing |
| Nav hiding is not the boundary | **PASS** | the page refuses independently of the link; asserted in the unit suite |
| No public `/api/performance/**` proxy | **PASS** | structural assertion in `boundaries.test.ts`, plus the new browser-side check below |
| No alternate client-facing analytics route | **PASS** | new `performanceBoundary.spec.ts`: 12 guessed paths all 404 **with the surface enabled**; `/performance/` is a 308 canonicalisation to the one route, not a second handler |
| Browser never addresses the engine | **PASS** | network observation across both populations and a selector submit: zero requests to the engine origin, zero analytics requests of any kind |
| Served HTML leaks no address, gate or credential | **PASS** | engine base URL, all three gate variables, the report path, `DATABASE_URL` and `postgresql://` are absent from the response body |
| Disclosure floor rejects without leaking counts | **PASS** | §3 above |
| Differencing closed | **PASS** | A12B complementary-filter test plus the new hidden-row breakdown test |
| Historical gated identically to forward | **PASS** | one router, one gate; the default-off test covers both paths |
| Errors disclose nothing sensitive | **PASS** | typed codes with a fixed message; tested for path, URL, count, instrument and outcome leakage |

**No gate was enabled in any public environment.** Both remain
default-off, and this branch changes neither default.

---

## 6. UI integrity audit

Audited without redesigning. Existing A12C behaviour was re-verified by
its own suites (555 web unit tests, 89 Playwright tests including the
axe audit). One compliance gap was found and fixed; nothing else
reproduced.

| §13.1 / A12A obligation | Result |
|---|---|
| Historical and forward never combined | **PASS** — one population at a time, separate requests, no combined option |
| `HISTORICAL_SIMULATED` label on every surface | **PASS** — badge, status card and provenance |
| 2022–2024 window stated | **PASS** — header and provenance |
| Target population named, never a default aggregate | **PASS** — population string on the header, the status card and the caption |
| Crypto TP1/TP2/TP3 kept separate | **PASS** |
| Cross-asset PRIMARY kept separate | **PASS** |
| TP-vs-SL always with Resolution Rate and sample size | **PASS** — one component renders the group; none renders TP-vs-SL alone |
| **Pooled figure not presented as per-timeframe** | **FIXED in A12D**, wording corrected at D206 — see below |
| No suppressed rate rendered as `0%`, bar, chart or share | **PASS** — and no `svg`/`canvas`/`progress`/`meter` exists in the distribution panel |
| Genuine zero, missing evidence and pending distinct | **PASS** |
| Row warnings correctly attributed | **PASS** — row warnings beside the row; dimension warnings scoped "not to *row*"; per-row notes in the table |
| Outcome counts and dispositions not mixed or double-counted | **PASS** — separate panels; the pending overlap was fixed at D201 |
| Target labels map to exact backend identifiers | **PASS** — label/value separation, `data-key` and tooltip carry the published key |
| Provenance visible and accurate | **PASS** |
| Loading, empty, error, withheld, insufficient states usable | **PASS**, with one deliberate deviation recorded below |

**The §13.1 gap, and the fix.** A breakdown row may combine
observations from more than one timeframe, and §13.1's final
prohibition is precisely about reading such a figure as representative
of each timeframe. Nothing on the page said so. A static note now
appears on every dimension except `timeframe`, whose rows are single
timeframes by construction.

> **Corrected at D206, after independent review.** The note first
> asserted that every non-timeframe slice pools *all seven* timeframes
> and is *dominated by the finest*. Neither is universally true of a
> published row: the accepted A10 evidence admits different timeframe
> sets per instrument — SPX and DJI are `D1` only, the forex cells
> exclude `H4`, the XAUUSD cells exclude `H4` and `D1` — and §13.1's
> finest-timeframe dominance describes the **global candidate
> population**, not every selected subgroup. Applied to a `D1`-only
> instrument the original wording was false. It also implied that
> switching `Group Results By` to `Timeframe` would show the selected
> row's timeframes; that control **replaces** the breakdown dimension
> and reports the target population's own timeframe rows, never an
> intersection with the chosen row — and no such intersection is
> published.

The note now says only what holds for every published row: a row may
combine timeframes, which ones and how heavily varies by instrument and
strategy, a pooled result is not a per-timeframe result, and the
timeframe breakdown replaces rather than filters. It quotes **no
research figure**, computes no share, and makes **no claim about any
particular row's composition** — the response does not carry it, and
inferring it would be inventing evidence.

**Deliberate deviation from §C.4's state table.** The design lists
*empty* ("no decisions observed yet") and *insufficient* as separate
presentations. They are deliberately merged for forward evidence,
because the backend refuses an empty population and a 29-signal
population identically — and it must: telling the reader "no
observations yet" when there are 29 would be false, while "below the
disclosure minimum" is true of both. Distinguishing them in the UI would
require the backend to disclose which case applies, which is the leak
the floor exists to prevent.

---

## 7. Test and check results

| Suite | Result |
|---|---|
| `ruff check` (engine) | **PASS** — all checks passed |
| `pytest` (engine, full) | **PASS** — **4,712 passed, 0 skipped**, with the disposable database and the authentic report both mounted |
| A12D engine integration (new) | **PASS** — 11 historical + 10 forward |
| `pnpm lint` | **PASS** |
| `pnpm typecheck` | **PASS** |
| `vitest run` | **PASS** — **555 passed** |
| `next build` | **PASS** |
| `playwright test` (full, incl. responsive + axe) | **PASS** — **89 passed** |
| axe-core, 6 page states | **PASS** — zero WCAG 2.1 A/AA violations, no rule disabled, nothing allowlisted |
| `git diff --check` | **PASS** — clean |

---

## 8. Honest NOT_RUN and limitations

| Item | Status | Blocker |
|---|---|---|
| Authentic A10B5 historical integration | **PASS here** | Environment-dependent: the artifact is mounted on this machine. On a machine without it, the eleven tests skip with a named `NOT_RUN` reason and **must not be reported as passing**. CI is such a machine. |
| Forward integration against a database | **PASS here** | Requires `VSIGNAL_TEST_DATABASE_URL`; skips as `NOT_RUN` otherwise |
| Live forward evidence breadth | **NOT_RUN** | A11E's untested scope is unchanged: crypto v3 live acquisition, and live `ACQUISITION_COVERAGE`, `GAP_RECORDED`, `EVIDENCE_CONFLICT` and mixed provenance. A12D added no provider call. |
| Reachability of an enabled deployment | **OPEN** | The web gate establishes the activation's *provenance*, not the environment's *reachability*. An operator exporting the variable in a publicly reachable deployment still enables the surface, and no in-application check can tell a restricted host from a public one. **A13.** |
| Authentication and authorization | **NOT IMPLEMENTED, by design** | A12D implements none. **A13.** |
| Publication approval | **OUTSTANDING** | No access-and-publication decision exists; neither gate may be enabled publicly until one does. **A13.** |
| Narrow forward filters | **CLOSED, intentionally** | They fail closed with 403 and are not offered as controls |
| Predictive accuracy / profitability / win rate / live performance | **NOT CLAIMED** | None is authorized, computed or displayed |

---

## 9. A13 handoff

1. **Decide access and publication** for forward and historical
   analytics, explicitly and on the record, before either gate is
   enabled anywhere reachable.
2. **Implement authentication and authorization.** A12 deliberately
   implements none; half an identity layer would be worse than none.
3. **Close the reachability gap.** Provenance is enforced; restricting
   *where* an enabled surface can be reached is an operator and
   deployment concern that the application cannot verify from inside.
4. **Decide the per-signal detail surface** (§B.2.2) and the Analyze-page
   forward strip (§C.3), both deferred at D198 for want of an
   authorization boundary.
5. **Revisit the disclosure floor** if and when an authenticated audience
   exists: the floor is a disclosure control for an unauthenticated
   reader, not an anonymity guarantee.
