# Option A / A2A Review Checklist — Provider-Neutral Chart Review Core (`chart-review-v0.1`)

Starting reviewed HEAD: `3e1f684667997e5161d64809550914072c905598` (A1B
externally accepted, D75).

**A2A ACCEPTED (D79), 2026-09-18.** Accepted after two external-review
hardening rounds (D77, D78) — see "Acceptance evidence (D79)" near the end
of this checklist. This acceptance covers the provider-neutral domain, the
privacy boundary, non-authoritative image semantics, deterministic
reconciliation, and safe failure behavior — explicitly **not** Gemini
Vision correctness, real screenshot extraction accuracy, real-provider
latency/reliability, public upload security, or multi-user isolation;
those remain A2B/A3/A7 responsibilities.

## Scope discipline
- [ ] No public chart-review API route added (`POST /.../chart-review` or
      otherwise); `app/main.py` router registration untouched.
- [ ] No A2B (concrete Gemini multimodal adapter) started.
- [ ] No frontend implementation.
- [ ] No authentication (users/sessions/JWT/OAuth/login pages/tenant
      tables).
- [ ] No DB migration.
- [ ] No change to `app/explanations/`, `app/market_data/`, `app/features/`,
      `app/signals/`, `app/risk/`, `app/persistence/`, `app/backtest/`,
      `app/api/`, `app/main.py`, or `app/config.py`.
- [ ] No accepted research evidence modified; no historical guard baseline
      SHA moved.
- [ ] No 2025 predictive-model performance accessed; no 2026 access.

## Product contract
- [ ] Product name is "AI Chart Review" — never "AI Prediction"/"AI
      Confidence"/"Guaranteed Signal" anywhere in code/docs.
- [ ] A chart screenshot is treated as user-provided, non-authoritative
      input throughout.
- [ ] The accepted A0 reconciliation classification set is exactly
      `MATCH`/`SYMBOL_MISMATCH`/`TIMEFRAME_MISMATCH`/`STALE_CHART`/
      `UNREADABLE_CHART`/`MISSING_CONTEXT`/`DATA_CONFLICT` — not renamed,
      merged, or extended.

## Frozen versions
- [ ] `CHART_REVIEW_CONTEXT_VERSION`/`CHART_READING_SCHEMA_VERSION`/
      `CHART_REVIEW_CONTRACT_VERSION`/`CHART_RECONCILIATION_VERSION`/
      `CHART_REVIEW_PROMPT_VERSION` all present, exact, and carried in
      `ChartReviewProvenance` on every result.

## Package layout
- [ ] Chart-review code confined to `services/engine/app/chart_review/`.
- [ ] No `google.genai`/OpenAI/Anthropic/image-generation SDK/external OCR
      library import anywhere in the package.
- [ ] No `services/engine/research/` import anywhere in the package
      (structural test).

## Domain boundary
- [ ] `ChartReviewContext` is built only from trusted `app.market_data`/
      `app.features`/`app.signals` objects — no client JSON deserializer
      for authoritative market facts.
- [ ] Context construction validates exact symbol/timeframe/analysis-
      open-time/feature-version alignment, UTC-only timestamps (candle,
      features, signal, market_data_as_of, and every `recent_candles`
      entry), and that the candle is closed.
- [ ] The selected `symbol`/`timeframe` must be exactly the canonical
      product universe (`app.market_data.symbols.SUPPORTED_SYMBOLS`/
      `TIMEFRAME_SECONDS`) — not merely mutually consistent across candle/
      features/signal, and never silently normalized (a lowercase or
      otherwise non-canonical selection is rejected outright).
- [ ] Every image-derived observation is wrapped in `ImageObservation[T]`
      with `source=IMAGE_EXTRACTION`/`authoritative=False` — pydantic
      rejects any attempt to construct one with `authoritative=True`.
- [ ] `ChartReading` (raw provider output) is `extra=forbid` and never
      required to be fully populated — every field but `readable` is
      nullable/empty.
- [ ] `ChartReviewResult` keeps `authoritative_market_snapshot` and
      `ai_chart_reading` structurally separate — never flattened into one
      merged object.
- [ ] `authoritative_market_snapshot` is populated on every result,
      including every failure; never contains an A2 image-derived value.
- [ ] `ai_chart_reading`/`classification`/`warnings` are populated only on
      `status=AVAILABLE`; never partial on failure.
- [ ] `GROUNDING_FAILURE` (A1A's status) is never reused for a valid
      image-derived number merely differing from backend data — that is
      `DATA_CONFLICT`, a reconciliation classification, not a status.

## Image validation
- [ ] MIME allowlist is exactly `image/png`/`image/jpeg`/`image/webp`.
- [ ] `MAX_CHART_IMAGE_BYTES = 8 * 1024 * 1024` frozen; exactly 8 MiB
      accepted, one byte over rejected.
- [ ] Zero-byte input rejected.
- [ ] Unsupported MIME rejected before any provider invocation.
- [ ] `ChartImageInput` never holds raw bytes; only
      `mime_type`/`byte_length`/`content_digest` (SHA-256, deterministic).
- [ ] Raw bytes never appear in repr, error text, or result provenance —
      verified directly in a test with an embedded marker string.
- [ ] EXIF/filename metadata never inspected or trusted.

## Provider abstraction
- [ ] `ChartVisionProvider` is a provider-neutral `async` Protocol,
      structurally distinct from A1A's `ExplanationProvider`.
- [ ] A2A does not reuse A1's "every number must already exist in backend
      facts" numeric rule for image extraction.
- [ ] `ChartVisionProviderRequest` carries only frozen versions,
      positioning constraints, the byte-free image envelope, optional
      non-binding user-selected symbol/timeframe hints, and the required
      output-section list.
- [ ] The provider never decides final reconciliation status — that is
      the service's/`reconcile()`'s responsibility only.
- [ ] The provider output schema has no field for confidence/probability/
      win-rate/expected-profit/predicted-price/guaranteed-BUY-SELL/
      backend-authoritative data.
- [ ] No live provider is invoked anywhere in A2A's tests or service code.

## Reconciliation
- [ ] One documented, deterministic precedence order:
      `UNREADABLE_CHART` > `MISSING_CONTEXT` > `SYMBOL_MISMATCH` >
      `TIMEFRAME_MISMATCH` > `STALE_CHART` > `DATA_CONFLICT` > `MATCH`.
- [ ] `UNREADABLE_CHART` fires exactly when `reading.readable is False`,
      regardless of any other field — proven to take precedence over a
      simultaneous symbol mismatch in a test.
- [ ] `MISSING_CONTEXT` fires when the reading lacks a visible symbol,
      visible timeframe, **visible timestamp** (corrected per external
      review, Finding 2 — an absent timestamp is never a silent `MATCH`),
      or any visible price information (current price or at least one
      price level) — proven to precede a symbol mismatch in a test.
- [ ] Symbol normalization strips only safe display formatting
      (slash/dash/whitespace) and uppercases; no fuzzy mapping of
      unrelated symbols.
- [ ] Timeframe normalization accepts only the explicit frozen aliases
      (`15m`/`1h`/`4h` plus canonical `M15`/`H1`/`H4`); an unrecognized
      value normalizes to a mismatch, never a guess.
- [ ] `STALE_AFTER_BARS = 2` frozen; the rule is `visible_timestamp <
      latest_closed_candle_open_time - 2 * timeframe_duration` (strict
      `<`); the exact boundary is proven NOT stale in a test.
- [ ] An absent visible timestamp never causes a guessed `STALE_CHART`
      verdict.
- [ ] `CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER = 1.0` frozen; the rule is
      `abs(visible_price - reference_close) > atr14 * 1.0` (strict `>`);
      exactly 1.0 ATR is proven NOT a conflict in a test.
- [ ] The price-conflict reference candle is resolved only by an exact
      chart-visible-timestamp match; no candle is invented when no exact
      match exists inside the supplied window.
- [ ] ATR14 is used only for the resolved reference candle when it is
      `context.candle` itself; a missing/non-finite/non-positive ATR, or
      an unresolvable reference candle, leaves the comparison
      `UNAVAILABLE` (corrected per external review, Finding 3 — this now
      surfaces `CHART_PRICE_COMPARISON_UNAVAILABLE` rather than silently
      returning `MATCH` with no warning), never guessed — proven in a
      test. The comparison never overloads a bare boolean to mean both
      "no conflict" and "could not compare".
- [ ] Support/resistance levels alone never cause `DATA_CONFLICT` in v0.1
      — proven in a test.
- [ ] Visual trend structure is never auto-equated with Technical Bias
      BUY/SELL/NO_TRADE.
- [ ] When multiple problems exist simultaneously, every detected warning
      (including `CHART_PRICE_COMPARISON_UNAVAILABLE` when applicable) is
      preserved while the top-level classification still obeys precedence
      — proven in a test.
- [ ] Every non-`MATCH` classification produces at least one of the seven
      frozen warning codes; `MATCH` may also legitimately carry
      `CHART_PRICE_COMPARISON_UNAVAILABLE`; no raw provider error ever
      leaks into a warning. No new `ReconciliationClassification` value
      was added for this.

## Claims
- [ ] A narrow, deterministic phrase check (not general NLP) rejects:
      guaranteed profit/buy/sell, win probability, probability of profit,
      validated confidence, certain to rise/fall, pasti profit/naik/turun.
- [ ] Obvious negative safety wording (e.g. "not guaranteed profit",
      "tidak pasti naik") is not rejected — proven directly in a test.
- [ ] **Corrected per external review (Finding 5):** only
      `trend_structure`/`limitations` (the provider's own interpretive
      prose) are scanned. `visible_indicators`/`annotations` (literal
      chart-visible content) are never scanned — a literal annotation
      containing a prohibited phrase (e.g. "win probability 95%") is
      preserved verbatim as a labeled `IMAGE_EXTRACTION`/
      `authoritative=False` observation and must NOT cause
      `INVALID_RESPONSE` — proven directly in a test — while the same
      phrase in `trend_structure` is still rejected — proven in a
      contrasting test.
- [ ] A claims hit maps to `INVALID_RESPONSE` with a fixed sanitized
      `failure_detail` ("chart vision response violates content policy")
      — never the matched phrase or any provider prose, never silently
      dropped.

## Service behavior
- [ ] `MAX_ATTEMPTS = 1`, `TIMEOUT_SECONDS = 20.0` frozen for the A2A
      offline core, with the rationale documented (heavier vision
      requests; A1 live evidence already showed >10s Gemini text latency;
      A2B collects real vision-latency evidence before any revision; no
      duplicate image-model cost during initial integration).
- [ ] `ChartReviewService.__init__` fail-fast rejects `timeout_seconds <=
      0`/`max_attempts < 1`.
- [ ] No provider configured -> `UNAVAILABLE`.
- [ ] Malformed/extra-field provider response -> `INVALID_RESPONSE`
      (strict schema validation).
- [ ] Provider timeout -> `TIMEOUT`.
- [ ] `ChartVisionProviderError` -> `PROVIDER_ERROR` with a sanitized
      `failure_detail`.
- [ ] An unexpected ordinary exception from a provider adapter is caught
      (never `BaseException`) and becomes a safe, non-retried
      `PROVIDER_ERROR` — proven in a test.
- [ ] No partial AI chart reading is ever returned on any failure path.
- [ ] The provider is invoked only after image validation succeeds —
      structurally, since `ChartImageInput` cannot exist unvalidated.
- [ ] Exactly one attempt occurs under the frozen policy even for a
      retryable provider error — proven in a test.
- [ ] Provider failure never damages or mutates the authoritative context
      — the same `authoritative_market_snapshot` is returned regardless of
      provider outcome.

## Privacy boundary
- [ ] No raw image bytes anywhere in `ChartReviewResult` or its
      provenance — only the SHA-256 digest.
- [ ] No Gemini interaction/file IDs exist anywhere in A2A (none apply —
      no provider is implemented yet).
- [ ] Whether uploaded images are retained is explicitly left to A3/A5,
      not decided in A2A.

## No public endpoint
- [ ] No `POST /.../chart-review` or multipart upload route exists.
- [ ] `app/main.py` is byte-for-byte unchanged.
- [ ] A3's future responsibilities (auth, authorization, per-user
      isolation, upload limits, public error redaction, rate limiting) are
      documented as deferred, not implemented.

## External-review hardening (post-A2A implementation)
- [ ] **Finding 1 (P0, image bytes):** `ChartImagePayload` (`image.py`) is
      an ephemeral `@dataclass` carrying `envelope: ChartImageInput` +
      `data: bytes`, built via `build_chart_image_payload()`; `data` is
      excluded from `__repr__`/`str()` via `field(repr=False)` — a
      mechanical guarantee, not a comment. `ChartVisionProvider.generate()`
      takes `(request, payload)` as two separate arguments — the payload
      is never merged into the pydantic `ChartVisionProviderRequest`, so
      that request stays safe to serialize. `ChartReviewService.review()`
      now takes a `ChartImagePayload`; only `payload.envelope` ever reaches
      `ChartReviewResult`/provenance. No base64 or other bytes-hiding
      transform used — the bytes are simply never placed on a
      logged/serialized object.
- [ ] Real image bytes proven to reach a fake `ChartVisionProvider`
      (`resource.received_bytes`), and a sentinel byte marker proven absent
      from request repr/str, request JSON serialization, result repr, and
      result JSON/provenance.
- [ ] **Finding 2 (P1, timestamp validation):** `ChartReading.
      visible_timestamp` has a `field_validator` rejecting a naive or
      non-zero-UTC-offset datetime at schema-validation time (never reaches
      `reconcile()`, never a `TypeError`) — safely contained as
      `INVALID_RESPONSE`. `reconcile()`'s minimum MATCH-capable context now
      also requires a visible timestamp — its absence is `MISSING_CONTEXT`,
      never a silent `MATCH`. `STALE_AFTER_BARS = 2` and the strict `<`
      exact-boundary-not-stale rule are unchanged.
- [ ] **Finding 3 (P1, failure_detail sanitization):** `failure_detail` is
      a fixed `Literal` type (`models.FailureDetail`) — pydantic itself
      rejects any other string at `ChartReviewResult` construction. Every
      call site in `service.py` uses one of the fixed sanitized strings
      (`"provider produced no response"`/`"chart vision provider
      error"`/`"invalid chart vision response"`/`"chart vision response
      violates content policy"`); no `str(exc)`/`repr(exc)`/raw
      `ValidationError` text/raw claims-hit text is ever stored. Sentinel-
      secret tests prove a `ChartVisionProviderError` message, an
      unexpected exception's text, and a `ValidationError`'s rejected input
      value cannot appear in `failure_detail` or `repr(result)`.
- [ ] **Finding 4 (version alignment):** `ChartReviewContext` construction
      enforces `features.feature_version == app.features.models.
      FEATURE_VERSION`, `signal.feature_version == FEATURE_VERSION`, and
      `signal.strategy_version == app.signals.STRATEGY_VERSION` — reusing
      the canonical production constants, no duplicated literal version
      strings. `app.features`/`app.signals` implementations unmodified.
- [ ] **Finding 5 (screenshot annotations):** `validate_chart_reading_
      claims()` scans only `trend_structure`/`limitations` (the provider's
      own interpretive prose); `visible_indicators`/`annotations` (literal
      chart-visible content) are never scanned, never rejected, and remain
      labeled `IMAGE_EXTRACTION`/`authoritative=False` verbatim — proven by
      a regression test with `annotation = "win probability 95%"`. A
      provider-authored `trend_structure = "guaranteed buy"` is still
      rejected — proven by a contrasting test.
- [ ] **Additional hardening:** `ImageObservation` now carries
      `extra="forbid"` — a nested extra field (e.g. `confidence`/
      `verified`) inside any observation is rejected as
      `INVALID_RESPONSE`, not silently ignored; `authoritative=True`
      remains mechanically impossible. `ChartReviewResult` carries a
      `model_validator(mode="after")` status invariant: `AVAILABLE`
      requires both `ai_chart_reading` and `classification`; every other
      status forbids both — enforced at construction, not by service
      convention.
- [ ] A2A still `REVIEW_PENDING` after this hardening pass — not marked
      accepted. A2B still `LOCKED`. No Gemini SDK added; no network call
      made anywhere in this task.

## External-review hardening, round 2 (final narrow pass)
- [ ] **Finding 1 (P1, payload validation bypass):** `ChartImagePayload`
      is now `mime_type: str` + `data: bytes = field(repr=False)` +
      `envelope: ChartImageInput = field(init=False)`; `__post_init__`
      always runs `build_chart_image_input(self.data, mime_type=self.
      mime_type)` and assigns the result via `object.__setattr__`.
      `envelope` is proven to be rejected as a constructor keyword
      argument (`TypeError`); direct construction
      (`ChartImagePayload(mime_type=..., data=...)`) is proven to still
      reject empty/over-8-MiB/unsupported-MIME bytes exactly like the
      builder; the resolved digest/length are proven always derived from
      the payload's own actual bytes — a metadata/data mismatch is
      impossible by construction, not merely discouraged.
      `ChartImageInput.model_config` includes `extra="forbid"`.
- [ ] Proof (end-to-end): the bytes a fake `ChartVisionProvider` actually
      receives (`payload.data`) hash/length exactly to `request.image`
      (`content_digest`/`byte_length`) — no caller-supplied digest/length
      can become authoritative metadata for different bytes.
- [ ] **Finding 2 (P1, canonical product universe):**
      `build_chart_review_context()` now requires `symbol in
      app.market_data.symbols.SUPPORTED_SYMBOLS` and `timeframe in
      app.market_data.symbols.TIMEFRAME_SECONDS` — reused, not
      duplicated. Deliberately does NOT call `validate_symbol()`/
      `validate_timeframe()` (those normalize case/whitespace before
      checking); a lowercase/non-canonical selection is proven rejected
      outright, never silently normalized. An unsupported symbol/
      timeframe is proven rejected even when candle/features/signal are
      all internally self-consistent with it. All four canonical symbols
      and all three canonical timeframes proven accepted. An unsupported
      timeframe is proven to never reach `reconcile()`'s
      `TIMEFRAME_SECONDS[...]` lookup (structurally impossible — every
      `ChartReviewContext` a correctly-written caller passes to
      `reconcile()` was built through the now-guarded builder), closing
      the prior potential `KeyError`. Existing symbol/timeframe
      cross-object mismatch tests remain green, unmodified in behavior.
- [ ] **Finding 3 (P1, price-comparison-unavailable surfaced):** the
      current-price check now resolves one of four explicit outcomes
      (`_PriceComparison`: `NOT_APPLICABLE`/`NO_CONFLICT`/`CONFLICT`/
      `UNAVAILABLE`) instead of overloading a bare `bool` to mean both
      "no conflict" and "could not compare". `UNAVAILABLE` appends a new
      warning, `CHART_PRICE_COMPARISON_UNAVAILABLE`; no new
      `ReconciliationClassification` value was added, and the existing
      frozen precedence is unchanged. Proven: exact candle + valid ATR +
      within threshold -> `MATCH`, no unavailable warning; exact candle +
      valid ATR + >1 ATR -> `DATA_CONFLICT`; exactly 1 ATR -> no
      `DATA_CONFLICT`; no exact reference candle + a visible current price
      -> unavailable warning; a recent-candle match with no ATR at that
      time -> unavailable warning; `atr14=None`/non-finite/`<=0` -> each
      independently triggers the unavailable warning; a higher-precedence
      problem (e.g. `STALE_CHART`/`SYMBOL_MISMATCH`) still preserves the
      unavailable warning alongside it when applicable, while the
      top-level classification still obeys precedence; `visible_current_
      price` absent (only other price levels present) never manufactures
      the warning merely because the comparison is inapplicable.
      Documented explicitly (`docs/A2_CHART_REVIEW.md`): a
      `classification=MATCH` result carrying this warning means no
      mismatch/conflict was detected by the checks that could run, but
      current-price consistency was NOT verified — future A4 UI work must
      not render it as a fully verified match.
- [ ] No new reconciliation classification added; the accepted seven-value
      set and its precedence order are byte-for-byte unchanged.
      `STALE_AFTER_BARS=2` (strict `<`), `CURRENT_PRICE_CONFLICT_ATR_
      MULTIPLIER=1.0` (strict `>`), `MAX_ATTEMPTS=1`,
      `TIMEOUT_SECONDS=20.0` all unchanged. A2B not started; no Gemini SDK
      added; no network call made anywhere in this task; no public
      route/auth/DB/frontend work. A2A still `REVIEW_PENDING`.

## Offline tests
- [ ] `tests/chart_review/` (`test_models.py`/`test_image.py`/
      `test_context.py`/`test_reconciliation.py`/`test_service.py`/
      `test_claims.py`) cover every item in this checklist, including both
      hardening rounds above.
- [ ] No `GEMINI_API_KEY`, no network call, no live Binance call anywhere
      in the suite.
- [ ] `services/engine/tests/chart_review/` — 149 tests, fully offline
      (was 96 before round 1, 127 after round 1, +22 in round 2).
- [ ] Full engine suite passes: 1419 passed, 89 skipped (was 1397 before
      this task).
- [ ] `./.venv/bin/ruff check .` clean.

## Documentation
- [ ] `docs/A2_CHART_REVIEW.md` created, documenting product contract,
      frozen versions, domain boundary, image validation, provider
      abstraction, reconciliation precedence/rules, claims policy, service
      behavior, privacy boundary, offline test strategy, and A2A
      limitations.
- [ ] `CURRENT_PHASE.md`, `docs/ROADMAP.md`, `docs/DECISIONS.md` (new
      decision entry), `docs/TESTING_STRATEGY.md` updated to mark A2 =
      `ACTIVE`, A2A = `REVIEW_PENDING`, A2B = `LOCKED`.
- [ ] `docs/PRODUCT_DECISION_SUPPORT_SPEC.md`/`docs/PRODUCT_ARCHITECTURE.md`/
      `docs/AI_EXPLANATION_CONTRACT.md` updated only as needed to point at
      the now-executable A2A contract (no rewrite of their accepted
      content).
- [ ] Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
      `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
      EXTERNAL HOLDOUT = `UNTOUCHED`.

## Git
- [ ] One separate commit on top of `3e1f684667997e5161d64809550914072c905598`,
      preferred message `feat: add VSignal chart review core`.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.
- [ ] `A2` marked `ACTIVE`, `A2A` marked `REVIEW_PENDING` (not `DONE`/
      `ACCEPTED`) — this task does not itself constitute external
      acceptance.

## Git — external-review hardening pass (separate commit)
- [ ] Separate commit on top of `e2b8a8b79ac1e6a07a086b8bc8ae81ae6fac7ccc`
      (the A2A implementation commit), preferred message `fix: harden
      chart review provider boundary`.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.
- [ ] `A2A` still marked `REVIEW_PENDING` (not `DONE`/`ACCEPTED`) — this
      hardening pass does not itself constitute external acceptance.
- [ ] Changes confined to `services/engine/app/chart_review/` and
      `services/engine/tests/chart_review/`; no A1/research/DB-Alembic/
      apps-web change; no historical guard baseline SHA moved.

## Git — external-review hardening pass, round 2 (separate commit)
- [ ] Separate commit on top of `83121ed76b8400152195d2a9b069744f6d67a7e4`
      (the round-1 hardening commit), preferred message `fix: close chart
      review validation gaps`.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.
- [ ] `A2A` still marked `REVIEW_PENDING` (not `DONE`/`ACCEPTED`) — this
      hardening pass does not itself constitute external acceptance.
- [ ] Changes confined to `services/engine/app/chart_review/` and
      `services/engine/tests/chart_review/`; no A1/research/DB-Alembic/
      apps-web change; no historical guard baseline SHA moved; A2B not
      started; no Gemini integration; no network call.

## Acceptance evidence (D79)
- [x] **All accepted guarantees confirmed** (see "Acceptance basis (D79)"
      in `docs/A2_CHART_REVIEW.md` for the full list): mechanical
      `source=IMAGE_EXTRACTION`/`authoritative=False`; structural
      separation of authoritative data and AI observations; raw bytes
      confined to the ephemeral `ChartImagePayload` with a self-derived,
      non-caller-suppliable envelope; raw bytes absent from result/
      provenance/request serialization/errors; canonical product universe
      enforced at the context builder; frozen feature/strategy versions
      enforced; UTC-only visible timestamps; the exact seven-value
      classification set and precedence; `STALE_AFTER_BARS=2`/
      `CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER=1.0` frozen and strict;
      explicit `NOT_APPLICABLE`/`NO_CONFLICT`/`CONFLICT`/`UNAVAILABLE`
      price-comparison outcome; `CHART_PRICE_COMPARISON_UNAVAILABLE`
      documented as never implying a verified match; screenshot
      annotations/indicator labels non-authoritative and unscanned;
      sanitized fixed `failure_detail`; provider failure cannot mutate
      authoritative data; no Gemini/upload/auth/frontend/DB/research
      integration present.
- [x] **Validation evidence accepted:** focused A2A 149 passed; full local
      1419 passed, 89 skipped, 33 warnings; CI run `35340583758`
      (`engine`=success, `web`=success), actual CI pytest 1508 passed, 33
      warnings.
- [x] **Acceptance scope recorded explicitly:** proves the provider-neutral
      domain, privacy boundary, non-authoritative image semantics,
      deterministic reconciliation, and safe failure behavior. Does NOT
      prove Gemini Vision correctness, real screenshot extraction
      accuracy, real-provider latency/reliability, public upload
      security, or multi-user isolation — those remain A2B/A3/A7.
- [x] No executable production code changed by this closeout; no live
      provider/network request made. See `docs/DECISIONS.md` D79 for full
      detail.

## Git — D79 acceptance closeout (separate commit)
- [ ] Separate commit, preferred message `docs: accept VSignal A2A chart
      review core`, documentation/status only.
- [ ] Pushed to `origin/main`, no amend, no force push.
- [ ] CI verified green.
- [ ] `A0`/`A1`/`A2A` = `DONE / ACCEPTED`; `A2` = `ACTIVE`; `A2B` =
      `UNLOCKED / NEXT`; `A3`–`A7` remain `LOCKED / FUTURE`.
