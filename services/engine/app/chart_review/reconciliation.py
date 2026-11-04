"""Deterministic reconciliation of an AI `ChartReading` against a trusted
`ChartReviewContext`.

One documented precedence order so the same inputs always produce the same
classification:

    1. UNREADABLE_CHART   — provider explicitly could not read the chart
    2. MISSING_CONTEXT    — readable but lacks minimum reconcilable context
    3. SYMBOL_MISMATCH    — identity mismatch precedes freshness/content
    4. TIMEFRAME_MISMATCH — identity mismatch precedes freshness/content
    5. STALE_CHART        — freshness precedes semantic content comparison
    6. DATA_CONFLICT      — semantic content comparison
    7. MATCH              — only after every applicable check passes

If multiple problems exist, every detected warning is preserved, while the
top-level classification always uses this precedence. The image reading is
never silently corrected.

MISSING_CONTEXT additionally names which required element was absent. Those
warnings are descriptive only: they neither change the classification nor
let a reading through that would otherwise be refused.
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum

from app.cross_asset.domain import CANONICAL_INSTRUMENTS
from app.market_data.symbols import SUPPORTED_SYMBOLS
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .context import ChartReviewContext
from .models import ChartReading, ReconciliationClassification, ReconciliationOutcome

#: A2A v0.1 freeze: a chart is stale if its visible timestamp is strictly
#: before (latest authoritative closed-candle open_time - this many bars).
STALE_AFTER_BARS = 2

#: A2A v0.1 freeze: a material current-price conflict exists when the
#: absolute difference between the image-visible current price and the
#: authoritative reference close strictly exceeds this many ATR14 units.
CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER = 1.0

CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET = "CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET"
CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME = "CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME"
CHART_APPEARS_STALE = "CHART_APPEARS_STALE"
CHART_READING_UNAVAILABLE = "CHART_READING_UNAVAILABLE"
CHART_CONTEXT_INCOMPLETE = "CHART_CONTEXT_INCOMPLETE"
#: Which element of the frozen minimum MATCH-capable context the *reading*
#: did not carry. Emitted alongside `CHART_CONTEXT_INCOMPLETE`, never
#: instead of it and never before it, and the `MISSING_CONTEXT`
#: classification is unchanged -- these only say *what* was absent from
#: the provider's output, so the UI can tell the user what to try next
#: instead of showing an opaque code. Nothing is guessed or relaxed.
#:
#: They describe the reading, not the screenshot. An absent field is
#: evidence that no usable value came back, and nothing more: the image
#: is not retained, so neither this module nor the UI can know whether a
#: value was present and missed.
CHART_SYMBOL_NOT_VISIBLE = "CHART_SYMBOL_NOT_VISIBLE"
CHART_TIMEFRAME_NOT_VISIBLE = "CHART_TIMEFRAME_NOT_VISIBLE"
CHART_TIMESTAMP_NOT_VISIBLE = "CHART_TIMESTAMP_NOT_VISIBLE"
CHART_PRICE_CONTEXT_NOT_VISIBLE = "CHART_PRICE_CONTEXT_NOT_VISIBLE"
CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA = "CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA"
#: Surfaced when a visible current price was supplied but could not
#: actually be reconciled against authoritative data (no exact-timestamp
#: reference candle, or no valid ATR at that reference time) — distinct
#: from "compared and found no conflict". A `MATCH` classification with
#: this warning present means: no mismatch/conflict was detected by the
#: checks that could run, but current-price consistency was NOT verified.
#: A4/UI must not render this as a fully verified match.
CHART_PRICE_COMPARISON_UNAVAILABLE = "CHART_PRICE_COMPARISON_UNAVAILABLE"

_SYMBOL_ALIAS_STRIP = re.compile(r"[\s/\-]")

#: Only the explicit aliases named in the accepted A0 contract, plus the
#: canonical forms themselves. Never a fuzzy/general symbol or timeframe
#: mapper.
_TIMEFRAME_ALIASES: dict[str, str] = {
    "1M": "M1",
    "5M": "M5",
    "15M": "M15",
    "30M": "M30",
    "1H": "H1",
    "4H": "H4",
    "1D": "D1",
    "M1": "M1",
    "M5": "M5",
    "M15": "M15",
    "M30": "M30",
    "H1": "H1",
    "H4": "H4",
    "D1": "D1",
}


class _PriceComparison(Enum):
    """Outcome of attempting to reconcile `visible_current_price` against
    authoritative data. `False`/`None` is deliberately never overloaded to
    mean both "no conflict" and "could not compare" — those are distinct
    outcomes with distinct warning behavior."""

    #: `visible_current_price` was not supplied — no warning is ever
    #: manufactured solely because current-price comparison is
    #: inapplicable.
    NOT_APPLICABLE = "NOT_APPLICABLE"
    #: A reference candle and valid ATR were both resolved, and the
    #: visible price is within the frozen tolerance.
    NO_CONFLICT = "NO_CONFLICT"
    #: A reference candle and valid ATR were both resolved, and the
    #: visible price strictly exceeds the frozen tolerance.
    CONFLICT = "CONFLICT"
    #: The comparison could not be safely executed at all (no exact
    #: chart-time reference candle inside the supplied window, or no
    #: valid ATR at that reference time) — never invented, never silently
    #: treated as "no conflict".
    UNAVAILABLE = "UNAVAILABLE"


def normalize_visible_symbol(raw: str) -> str:
    """Strip safe display formatting (slash/dash/whitespace) and uppercase
    — e.g. ``"btc/usdt"``/``"BTC-USDT"`` -> ``"BTCUSDT"``. Never a fuzzy
    map of unrelated symbols."""
    return _SYMBOL_ALIAS_STRIP.sub("", raw).upper()


#: Every canonical market Chart Review can be asked about, as
#: `normalize_visible_symbol()` would render it. Crypto tickers and
#: cross-asset instrument ids already *are* their normalized form.
_CANONICAL_MARKETS: frozenset[str] = frozenset(SUPPORTED_SYMBOLS) | frozenset(
    CANONICAL_INSTRUMENTS
)

#: Chart display strings observed identifying a canonical market on a
#: real chart, with the exact observation that justifies each one.
#: A name nobody has seen on a chart is a guess, and a guess here
#: silently equates two instruments.
_OBSERVED_CHART_DISPLAY_NAMES: dict[str, str] = {
    # TradingView's instrument description for XAUUSD, returned by the
    # vision provider in place of the ticker (owner UAT, Case B).
    "Gold Spot / U.S. Dollar": "XAUUSD",
    # TradingView's instrument description for Binance BTCUSDT, returned
    # the same way in the first reported Chart Review case.
    "Bitcoin / TetherUS": "BTCUSDT",
}


class ChartAliasRegistryError(RuntimeError):
    """A chart display alias could not be admitted safely.

    Raised at import, so a registry that cannot be built fails the
    service's startup rather than silently resolving the wrong
    instrument. Deliberately not an `assert`: assertions vanish under
    `python -O`, which would turn every guard below into a no-op in
    exactly the deployment where it matters.
    """


def _carries_its_ticker(normalized_display_name: str, instrument: str) -> bool:
    """Whether an internal display name explicitly names its instrument.

    The gate that admits a declared `display_name` to the registry at
    all. `"Gold (XAU/USD)"` normalizes to `"GOLD(XAUUSD)"`, which spells
    out `XAUUSD`, so the label identifies that instrument and no other.
    `"S&P 500"`, `"Dow Jones Industrial Average"`, `"WTI Crude Oil"` and
    `"Brent Crude Oil"` do not name a ticker: they are UI descriptions
    that could equally denote a different venue or product variant
    (a future, a CFD, a different index calculation), so they are
    **not** admitted and stay unmapped.

    This is a provenance check on our own labels before they enter the
    registry -- never a way of matching a chart string. Lookups in
    `resolve_visible_symbol()` remain exact-key only.
    """
    return instrument in normalized_display_name


def _build_display_aliases() -> dict[str, str]:
    """The closed alias registry, keyed by normalized display string.

    Two closed sources: display strings actually observed on real charts,
    and the engine's own declared `display_name` **only** where that
    label explicitly carries the instrument's ticker. Nothing is derived
    by pattern, substring or similarity.

    An alias asserts instrument identity only. It says nothing about the
    source feed, the venue, or price equivalence -- those remain the
    authoritative snapshot's, which this never touches.
    """
    aliases: dict[str, str] = {}

    def _record(raw: str, instrument: str) -> None:
        if instrument not in _CANONICAL_MARKETS:
            raise ChartAliasRegistryError(
                f"chart display alias {raw!r} resolves to {instrument!r}, "
                f"which is not a canonical market"
            )
        key = normalize_visible_symbol(raw)
        if key in _CANONICAL_MARKETS:
            # Several declared display names already normalize to their
            # own ticker ("EUR/USD" -> EURUSD). Those need no alias --
            # `resolve_visible_symbol()` matches the canonical universe
            # first -- but a display name normalizing to a *different*
            # market would silently equate two instruments.
            if key != instrument:
                raise ChartAliasRegistryError(
                    f"display name {raw!r} of {instrument!r} normalizes to "
                    f"canonical market {key!r}"
                )
            return
        existing = aliases.get(key)
        if existing is not None and existing != instrument:
            raise ChartAliasRegistryError(
                f"chart display alias {key!r} is ambiguous between "
                f"{existing!r} and {instrument!r}"
            )
        aliases[key] = instrument

    for raw, instrument in _OBSERVED_CHART_DISPLAY_NAMES.items():
        _record(raw, instrument)
    for instrument, spec in CANONICAL_INSTRUMENTS.items():
        if _carries_its_ticker(normalize_visible_symbol(spec.display_name), instrument):
            _record(spec.display_name, instrument)

    return aliases


#: Normalized display string -> canonical market. An alias can never
#: shadow a real ticker: `resolve_visible_symbol()` matches the canonical
#: universe first, and the check below keeps the two sets disjoint so
#: that ordering is belt-and-braces rather than load-bearing.
CHART_DISPLAY_ALIASES: dict[str, str] = _build_display_aliases()

if set(CHART_DISPLAY_ALIASES) & _CANONICAL_MARKETS:
    raise ChartAliasRegistryError(
        "a chart display alias must not collide with a canonical market id: "
        f"{sorted(set(CHART_DISPLAY_ALIASES) & _CANONICAL_MARKETS)}"
    )


def resolve_visible_symbol(raw: str) -> str:
    """Canonical market for an image-visible symbol string.

    Formatting normalization first (the accepted
    `normalize_visible_symbol()`, unchanged). A result that is already a
    canonical market is returned as-is. Otherwise the closed
    `CHART_DISPLAY_ALIASES` registry is consulted by **exact** key.

    An unrecognised string is returned normalized but unmapped, so a
    genuinely different instrument stays a genuine `SYMBOL_MISMATCH`.
    There is no fuzzy match, no substring test, no similarity score and
    no broad family alias: "Gold Spot / U.S. Dollar" resolves because
    that exact string was observed identifying XAUUSD, while a bare
    "Gold" resolves to nothing at all.
    """
    normalized = normalize_visible_symbol(raw)
    if normalized in _CANONICAL_MARKETS:
        return normalized
    return CHART_DISPLAY_ALIASES.get(normalized, normalized)


def normalize_visible_timeframe(raw: str) -> str | None:
    """Return the canonical timeframe for an explicit alias, or `None` if
    the value is not one of the accepted aliases/canonical forms — a
    `None` result is treated as a mismatch, never guessed."""
    return _TIMEFRAME_ALIASES.get(raw.strip().upper())


def reconcile(context: ChartReviewContext, reading: ChartReading) -> ReconciliationOutcome:
    warnings: list[str] = []

    if not reading.readable:
        return ReconciliationOutcome(
            classification=ReconciliationClassification.UNREADABLE_CHART,
            warnings=(CHART_READING_UNAVAILABLE,),
        )

    has_symbol = reading.visible_symbol is not None
    has_timeframe = reading.visible_timeframe is not None
    has_timestamp = reading.visible_timestamp is not None
    has_price_context = (
        reading.visible_current_price is not None or len(reading.visible_price_levels) > 0
    )
    # An absent visible timestamp is never guessed and is itself part of
    # the frozen minimum MATCH-capable context (A2A spec): without it,
    # staleness/current-price reconciliation cannot be performed at all,
    # so the reading is MISSING_CONTEXT rather than silently MATCH.
    if not (has_symbol and has_timeframe and has_timestamp and has_price_context):
        missing = [CHART_CONTEXT_INCOMPLETE]
        if not has_symbol:
            missing.append(CHART_SYMBOL_NOT_VISIBLE)
        if not has_timeframe:
            missing.append(CHART_TIMEFRAME_NOT_VISIBLE)
        if not has_timestamp:
            missing.append(CHART_TIMESTAMP_NOT_VISIBLE)
        if not has_price_context:
            missing.append(CHART_PRICE_CONTEXT_NOT_VISIBLE)
        return ReconciliationOutcome(
            classification=ReconciliationClassification.MISSING_CONTEXT,
            warnings=tuple(missing),
        )

    normalized_symbol = resolve_visible_symbol(reading.visible_symbol.value)
    symbol_mismatch = normalized_symbol != context.selected_symbol
    if symbol_mismatch:
        warnings.append(CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET)

    normalized_timeframe = normalize_visible_timeframe(reading.visible_timeframe.value)
    timeframe_mismatch = normalized_timeframe != context.selected_timeframe
    if timeframe_mismatch:
        warnings.append(CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME)

    stale = _is_stale(context, reading)
    if stale:
        warnings.append(CHART_APPEARS_STALE)

    price_comparison = _compare_current_price(context, reading)
    price_conflict = price_comparison is _PriceComparison.CONFLICT
    if price_conflict:
        warnings.append(CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA)
    elif price_comparison is _PriceComparison.UNAVAILABLE:
        warnings.append(CHART_PRICE_COMPARISON_UNAVAILABLE)

    if symbol_mismatch:
        classification = ReconciliationClassification.SYMBOL_MISMATCH
    elif timeframe_mismatch:
        classification = ReconciliationClassification.TIMEFRAME_MISMATCH
    elif stale:
        classification = ReconciliationClassification.STALE_CHART
    elif price_conflict:
        classification = ReconciliationClassification.DATA_CONFLICT
    else:
        classification = ReconciliationClassification.MATCH

    return ReconciliationOutcome(classification=classification, warnings=tuple(warnings))


def _is_stale(context: ChartReviewContext, reading: ChartReading) -> bool:
    # In `reconcile()`'s own flow this is unreachable (an absent timestamp
    # is already caught as MISSING_CONTEXT above) — kept as a defensive
    # guard so this helper stays safe and independently unit-testable: no
    # visible timestamp is ever guessed, never inferred as stale.
    if reading.visible_timestamp is None:
        return False
    authoritative_time = context.candle.open_time
    if isinstance(authoritative_time, datetime):
        timeframe_seconds = TIMEFRAME_SECONDS_V2[context.selected_timeframe]
        threshold = authoritative_time - timedelta(
            seconds=timeframe_seconds * STALE_AFTER_BARS
        )
        return reading.visible_timestamp.value < threshold

    # A genuine D1 cash-index bar has a provider session date, not an
    # intraday timestamp. Compare the screenshot's visible UTC date with
    # the oldest of the latest three authoritative sessions when possible,
    # preserving the frozen "strictly older than two bars" policy without
    # inventing a midnight timestamp or assuming weekends are sessions.
    dated = [
        candle.open_time
        for candle in context.recent_candles
        if isinstance(candle.open_time, date) and not isinstance(candle.open_time, datetime)
    ]
    threshold_date = (
        dated[-(STALE_AFTER_BARS + 1)]
        if len(dated) > STALE_AFTER_BARS
        else authoritative_time
    )
    return reading.visible_timestamp.value.date() < threshold_date


def _compare_current_price(
    context: ChartReviewContext, reading: ChartReading
) -> _PriceComparison:
    if reading.visible_current_price is None:
        return _PriceComparison.NOT_APPLICABLE
    if reading.visible_timestamp is None:
        # Unreachable in `reconcile()`'s own flow (MISSING_CONTEXT catches
        # this first) — defensive guard for safe, independent unit testing.
        return _PriceComparison.UNAVAILABLE

    reference_candle = None
    if _same_observation(reading.visible_timestamp.value, context.candle.open_time):
        reference_candle = context.candle
    else:
        for candle in context.recent_candles:
            if _same_observation(reading.visible_timestamp.value, candle.open_time):
                reference_candle = candle
                break

    if reference_candle is None:
        # No exact chart-time candle available inside the supplied
        # authoritative window — never invent one; comparison unavailable.
        return _PriceComparison.UNAVAILABLE

    # ATR14 is only known for `context.candle` itself (the sole FeatureRow
    # supplied) — an older `recent_candles` match has a close but no known
    # ATR, so the conflict check is unavailable for it, same as a missing
    # ATR on the current candle.
    if reference_candle is not context.candle:
        return _PriceComparison.UNAVAILABLE

    atr = context.features.atr14
    if atr is None or not math.isfinite(atr) or atr <= 0:
        return _PriceComparison.UNAVAILABLE

    diff = abs(reading.visible_current_price.value - reference_candle.close)
    threshold = Decimal(str(atr)) * Decimal(str(CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER))
    return _PriceComparison.CONFLICT if diff > threshold else _PriceComparison.NO_CONFLICT


def _same_observation(visible: datetime, authoritative: datetime | date) -> bool:
    if isinstance(authoritative, datetime):
        return visible == authoritative
    return visible.date() == authoritative
