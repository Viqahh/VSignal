# A2C — Chart Review Interpretation v0.2 (official phase prompt)

**Status: AUTHORIZED (owner, 2026-11-16). Parallel non-release workstream.**
**Authorizes implementation only. Does not authorize push, merge, deploy,
release, or any claim of acceptance.**

## 1. Why this phase exists

A2 (A2A + A2B) is `DONE / ACCEPTED` and delivered Chart Review as a
*screenshot extractor*: symbol, timeframe, price, one free-text
`trend_structure`, flat support/resistance decimal lists, literal
indicator labels, annotations, limitations. That contract is
`chart-reading-schema-v0.1` / `chart-review-v0.1`, frozen and
`extra="forbid"`.

The product gap: the surface reads a chart but does not *interpret* it,
so the user receives OCR rather than technical reading. A2C adds
**structured, grounded interpretation** inside the same accepted
boundary. It does not change what decides a trade.

## 2. Relationship to the active release lineage

- **A12 remains the active closeout** (`CLOSEOUT / INDEPENDENT
  ACCEPTANCE PENDING`). A2C does not advance, block, or claim any part
  of it.
- **A13 remains `LOCKED / FUTURE`.** A2C adds no authentication, access
  policy, protected analytics, or public metric publication.
- **A2A/A2B acceptance is untouched.** A2C neither reopens nor re-claims
  them; v0.1 remains a valid, supported contract.
- A2C is explicitly a **non-release workstream**: local implementation
  and local verification only.

## 3. Scope — what A2C MAY add

A versioned, strictly additive `chart-reading-schema-v0.2` /
`chart-review-v0.2` / `chart-review-prompt-v0.2` carrying structured
interpretation for:

1. **Market structure** — trend direction, swing sequence
   (HH / HL / LH / LL), consolidation / breakout / breakdown phase,
   momentum state, each with visual evidence.
2. **Support & resistance zones** — bounded price zones with the reason
   the level was selected, observed retest / rejection / break
   interactions, and an invalidation condition.
3. **Visible indicators** — interpretation of indicators that are
   *actually legible* on the screenshot only; absent indicators are
   reported as not visible, never inferred.
4. **Conditional bullish / bearish scenarios** — educational
   conditional structure (evidence, trigger, confirmation,
   invalidation), at most one per direction.

Plus a re-hierarchized Chart Review UI (see §6).

## 4. Scope — what A2C MUST NOT do

- No probability, confidence score, win rate, expectancy, or any numeric
  likelihood, anywhere, in any field.
- No trade recommendation, entry/stop/target instruction, position
  sizing, or execution guidance derived from an image.
- **No pixel / coordinate visual annotation overlay.** Explicitly OUT OF
  SCOPE for A2C. Levels are rendered as structured cards. A fabricated
  overlay is worse than no overlay.
- No change to the deterministic decision authority. The engine's
  `technical_bias` / cross-asset decision remains the sole BUY / SELL /
  NO_TRADE source; an image never decides, corroborates-into, or vetoes
  it.
- No change to strategy, risk calculation, NEWS, monitoring, scanner,
  historical evaluation, provider selection, provider defaults, or any
  production environment variable.
- No relaxation of `app/ai_claim_denials.py`. Chart Review keeps the
  narrow default policy; `bare_noun_patterns` stays scoped to
  cross-asset.
- No symbol-identity inference. `BTCUSD` is never treated as `BTCUSDT`
  without instrument evidence.
- No permanent screenshot storage, and no API key in any log, test
  output, or report.
- No paid provider call during A2C implementation or verification.

## 5. Mandatory invariants (fail-closed)

- `MISSING_CONTEXT` / `Not Verified` stays fail-closed when a UTC
  timestamp is unavailable. Visual interpretation may still render,
  clearly labelled as unverified.
- Every image-derived value stays `source=IMAGE_EXTRACTION`,
  `authoritative=False`, mechanically — including every new
  interpretation block.
- `extra="forbid"` is preserved on `ChartReading` and applies to every
  new nested model.
- Reconciliation logic, precedence order, and
  `chart-reconciliation-v0.2` are **unchanged**. Reconciliation never
  reads an interpretation field.
- Provider output is never trusted: schema validation, claim validation,
  then reconciliation, in that order, unchanged.
- Evidence is required *mechanically*, not merely requested in the
  prompt: an interpretation claim with no substantive written
  justification is a schema validation failure (`INVALID_RESPONSE`), not
  a rendered claim.
- **No semantic or image grounding is claimed.** The evidence check is
  structural (present, long enough, contains a letter, passes the
  prohibited-claim scan). Nothing re-reads the screenshot, so a fluent
  fabrication passes. Reconciliation against authoritative market data
  stays the only verification, and interpretation never decides
  anything. Do not describe this phase as "grounded" without that
  qualification.

## 6. UI hierarchy (fixed order)

1. Visual Analysis Summary
2. Market Structure
3. Support & Resistance
4. Visible Indicators
5. Bullish / Bearish Scenarios
6. Verified Reconciliation
7. Advanced Evidence & Limitations

Dark/gold VSignal styling, responsive desktop/mobile, compact cards,
progressive disclosure for technical detail, minimal empty space.
Sections 2-5 are omitted entirely when the provider returned nothing for
them — an empty card is noise, and a placeholder invites invention.

## 7. Compatibility requirement

v0.2 is **strictly additive**. Every new field is nullable or
empty-defaulted, so:

- a stored `chart-reading-schema-v0.1` payload still validates and still
  replays through History unchanged,
- the web contract accepts both shapes,
- no existing field changes name, type, or meaning.

## 8. Verification gate (local only)

Focused engine tests, v0.1 compatibility/replay regressions, claim and
security regressions, `ruff check` (changed files only — the repository
is not `ruff format` clean as a whole and CI runs `ruff check`),
`pnpm lint`, `pnpm typecheck`, `pnpm test:run`, `pnpm build`.

Never claim success for a check that was not run.

## 9. Preview test plan (run only after owner approval)

**Correction to an earlier draft of this plan:** a readable UTC
timestamp does **not** imply `Verified`. `MATCH` requires *all* of
`reconcile()`'s conditions to hold at once — the reading is `readable`;
visible symbol, visible timeframe, visible timestamp and some visible
price context are **all** present; the normalized symbol equals the
selected symbol; the normalized timeframe equals the selected timeframe;
the chart is not stale against `STALE_AFTER_BARS`; and the visible price
does not conflict with the authoritative candle beyond the ATR bound.
Any one of those failing yields `SYMBOL_MISMATCH`, `TIMEFRAME_MISMATCH`,
`STALE_CHART`, `DATA_CONFLICT` or `MISSING_CONTEXT`, in that precedence.
So a test step may only assert `Verified` when it controls every one of
those conditions.

1. **Recent chart of the selected market and timeframe, symbol and
   timeframe labels and the time axis all in frame.** Expect sections
   1-7 to render. `Verified` is expected *only if* the chart is genuinely
   current and its price agrees with the authoritative candle; otherwise
   record the classification actually returned and check it is the
   correct one, which is a pass, not a failure.
2. **The same chart cropped so the time axis is gone.** Expect
   `MISSING_CONTEXT` / `Not Verified`, and the interpretation sections
   still rendering above it with the unverified note.
3. **A deliberately mismatched market** (chart of a different symbol
   than the one selected). Expect `SYMBOL_MISMATCH`, not a merged or
   fabricated reading.
4. **A genuinely old chart.** Expect `STALE_CHART`, presented as old
   rather than as an upload failure.
5. **A chart with no indicators drawn.** The Visible Indicators section
   must be absent — not an empty card, and no inferred EMA/RSI/MACD.
6. **A blurry or non-chart image.** Expect `UNREADABLE_CHART` and no
   fabricated structure.
7. **Phone width (390px).** No horizontal scroll; scenario and zone
   cards stack.
8. **Scan the rendered page** for any `%`, "probability", "win rate",
   "confidence", or entry/stop/target instruction. There must be none.
9. **Save to History, reopen the stored artifact.** It must replay
   identically. A save minted against a *different* engine build than
   the one serving the save may be rejected — that is the capture-token
   version boundary failing closed, not a defect.

Record the classification returned for every step. An interpretation
that reads plausibly is **not** evidence that the reading is correct:
A2C verifies that the provider gave a reason, never that the reason
matches the image (§5).

## 10. Stop condition

Stop after local implementation and local verification. Report changed
files, test results, remaining risks, SHA/branch, and GO/NO-GO. Wait for
explicit owner approval before any push, merge, or deployment.
