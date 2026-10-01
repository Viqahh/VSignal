"""A10B5 production lower-timeframe evidence cursor.

The accepted resolver ``historical-outcome-policy-v0.2`` already owns every
semantic question about finer-timeframe evidence: finest-first preference,
full-base-candle ambiguity escalation, exact OHLC reconstruction, exact
temporal coverage, partial-horizon Mode B, fallback from an unusable finer
candidate to an accepted coarser one, ``AMBIGUOUS`` and
``INSUFFICIENT_DATA``. None of that is re-decided here.

This module does exactly one thing: **supply genuine sealed lower candles
for one decision's ``[entry_time, expires_at]`` window**, and let the
resolver judge them. It fills nothing, interpolates nothing, forward-fills
nothing and never rewrites an OHLC to make a reconstruction succeed, so a
real gap stays visible as a gap and the outcome degrades on the resolver's
own terms.

Three properties are load-bearing.

**One monotonic scan per lower series per execution unit.** Requests inside
one unit are chronological, so each lower series is opened once and read
forwards. A later decision never reopens it and never seeks backwards.

**Bounded memory.** Only the candles a future request can still need are
retained: everything starting before the current request's entry is
evicted, and reading stops at the first candle that closes past the
horizon. No full series, and no M1 year, is ever materialized.

**Stage C only.** A cursor is reached from the outcome resolution path
alone. Features, strategy selection, direction, signal strength, entry,
stop and targets are all computed before any lower candle is read, so
configuring a cursor cannot move a decision.
"""

from __future__ import annotations

import hashlib
import json
from collections import deque
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .aggregation import outcome_bar
from .cross_asset_dataset import (
    CROSS_ASSET_SERIES_KEYS,
    CrossAssetSeriesKey,
    iter_cross_asset_series,
)
from .dataset import DatasetSeriesKey
from .domain import HISTORICAL_OUTCOME_POLICY_VERSION
from .errors import HistoricalEvaluationError
from .outcomes import LOWER_TIMEFRAME_PREFERENCE, OutcomeCandle
from .persistence import iter_persisted_series

__all__ = [
    "LOWER_EVIDENCE_CURSOR_VERSION",
    "LowerEvidenceAudit",
    "LowerEvidenceAvailability",
    "LowerEvidenceCursor",
    "LowerEvidenceError",
    "FamilySource",
    "LowerEvidenceProvider",
    "LowerSeriesFor",
    "SeriesOpener",
    "audit_lower_evidence",
    "cross_asset_opener",
    "crypto_opener",
    "unit_lower_evidence",
    "production_lower_evidence",
    "sealed_lower_timeframes",
]

#: The B5-owned identity of this evidence channel. It is bound into the
#: observation shard identity, the aggregate-unit source, the run identity
#: and the report, so a unit produced with no production lower evidence can
#: never resume as equivalent to one produced with it.
#:
#: The accepted outcome policy itself did **not** change and is not bumped:
#: this version names the *supplier*, not the semantics.
LOWER_EVIDENCE_CURSOR_VERSION = "a10b5-lower-evidence-cursor-v0.1"

#: Module-private, exactly like the sealed-origin sentinels elsewhere in A10.
#: A caller outside this module cannot name it, so a hand-built provider
#: cannot claim production provenance for its readers, roots and audit.
_PRODUCTION_ORIGIN = object()


class LowerEvidenceError(HistoricalEvaluationError):
    """A lower-evidence source could not be opened."""

    code = "HISTORICAL_LOWER_EVIDENCE_ERROR"


#: The one minimal interface both families implement: given an instrument
#: and a lower timeframe, a fresh chronological iterator of genuine sealed
#: candles. Deliberately a callable rather than a class hierarchy -- there
#: are exactly two readers and neither needs a framework.
SeriesOpener = Callable[[str, str], Iterator[OutcomeCandle]]

#: The Stage-C request both replay seams make: one decision's
#: ``[entry_time, expires_at]`` window in, genuine lower candles keyed by
#: lower timeframe out. Identical for both families on purpose -- the
#: window is the whole question, so neither seam needs its own signature.
LowerSeriesFor = Callable[
    [datetime, datetime], Mapping[str, Sequence[OutcomeCandle]] | None
]


def _sha256_json(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


# --------------------------------------------------------------------------- #
# Family-specific readers behind that one interface
# --------------------------------------------------------------------------- #


def cross_asset_opener(root: Path) -> SeriesOpener:
    """Sealed cross-asset bars, converted by the accepted Stage-C converter.

    ``outcome_bar`` is reused rather than re-derived, so a lower bar lands
    on exactly the same bar clock Stage A and Stage C already agree on.
    """

    def open_series(instrument: str, timeframe: str) -> Iterator[OutcomeCandle]:
        key = CrossAssetSeriesKey(instrument, timeframe)
        return (outcome_bar(key, bar) for bar in iter_cross_asset_series(root, key))

    return open_series


def crypto_opener(root: Path) -> SeriesOpener:
    """Sealed crypto candles. The accepted `Candle` already *is* the input
    protocol, and the accepted reader is already streaming and bounded."""

    def open_series(symbol: str, timeframe: str) -> Iterator[OutcomeCandle]:
        return iter_persisted_series(root, DatasetSeriesKey(symbol, timeframe))

    return open_series


# --------------------------------------------------------------------------- #
# Availability: what the policy accepts vs what the sealed universe has
# --------------------------------------------------------------------------- #


def sealed_lower_timeframes(
    base_timeframe: str, sealed: Collection[str]
) -> tuple[str, ...]:
    """The accepted candidates for ``base_timeframe`` that genuinely exist.

    Order is the accepted finest-first preference order, unchanged -- this
    filters that tuple, it never reorders or extends it.
    """
    return tuple(
        timeframe
        for timeframe in LOWER_TIMEFRAME_PREFERENCE[base_timeframe]
        if timeframe in sealed
    )


@dataclass(frozen=True)
class LowerEvidenceAvailability:
    """One base cell's accepted candidates and the sealed subset of them.

    The distinction is deliberate and is **not** a corruption signal.
    ``accepted`` empty means the outcome policy defines no finer timeframe
    at all (base ``M1``). ``unsealed`` non-empty means the policy would
    accept finer evidence but the sealed universe does not provide that
    series (``SPX/D1``, ``DJI/D1``, the deliberately excluded forex/XAU
    ``H4``). Neither blocks production.
    """

    accepted: tuple[str, ...]
    sealed: tuple[str, ...]

    @property
    def unsealed(self) -> tuple[str, ...]:
        return tuple(item for item in self.accepted if item not in self.sealed)

    def payload(self) -> dict[str, object]:
        return {
            "accepted_by_policy": list(self.accepted),
            "sealed": list(self.sealed),
            "accepted_but_not_sealed": list(self.unsealed),
        }


@dataclass(frozen=True)
class LowerEvidenceAudit:
    """The deterministic availability audit over the verified universe.

    ``unopenable`` is the only failure condition: a series the sealed
    universe claims to provide but the cursor cannot actually open. A cell
    with no finer data at all is simply recorded as such.
    """

    cells: Mapping[str, LowerEvidenceAvailability]
    unopenable: tuple[str, ...]

    @property
    def passes(self) -> bool:
        return not self.unopenable

    def availability_for(self, family: str, instrument: str, timeframe: str) -> (
        LowerEvidenceAvailability
    ):
        return self.cells[f"{family}/{instrument}/{timeframe}"]

    def family_payload(self, family: str) -> dict[str, object]:
        prefix = f"{family}/"
        selected = {
            cell[len(prefix) :]: value.payload()
            for cell, value in sorted(self.cells.items())
            if cell.startswith(prefix)
        }
        return {
            "cells": len(selected),
            "cells_with_sealed_lower_evidence": sum(
                1 for value in selected.values() if value["sealed"]
            ),
            "cells_with_no_lower_timeframe_by_policy": sum(
                1 for value in selected.values() if not value["accepted_by_policy"]
            ),
            "cells_with_unsealed_accepted_lower": sum(
                1 for value in selected.values() if value["accepted_but_not_sealed"]
            ),
            "availability": selected,
        }

    def digest(self) -> str:
        """Binds the exact availability map without serializing it twice."""
        return _sha256_json(
            {
                "lower_evidence_cursor_version": LOWER_EVIDENCE_CURSOR_VERSION,
                "preference_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
                "cells": {
                    cell: value.payload() for cell, value in sorted(self.cells.items())
                },
            }
        )

    def require_matches(self, other: LowerEvidenceAudit) -> None:
        """Both audits must describe the same channel, or neither is usable.

        A plan becomes production-ready from *its* audit, so the provider the
        run is actually handed has to be that same audit: same cursor
        version, same availability for every audited cell, and therefore the
        same digest. Compared field by field as well as by digest, so the
        error says which cell disagreed instead of only that a hash moved.
        """
        if self.cursor_version != other.cursor_version:
            raise LowerEvidenceError(
                f"lower-evidence cursor version {other.cursor_version!r} does "
                f"not match the audited {self.cursor_version!r}"
            )
        if set(self.cells) != set(other.cells):
            differing = sorted(set(self.cells) ^ set(other.cells))
            raise LowerEvidenceError(
                f"lower-evidence availability covers different cells: {differing}"
            )
        for cell, availability in sorted(self.cells.items()):
            if other.cells[cell] != availability:
                raise LowerEvidenceError(
                    f"lower-evidence availability for {cell} does not match "
                    "the audited plan"
                )
        if not other.passes:
            raise LowerEvidenceError(
                f"the supplied lower-evidence audit does not pass: "
                f"{list(other.unopenable)}"
            )
        if self.digest() != other.digest():
            raise LowerEvidenceError(
                "the supplied lower-evidence audit digest does not match the "
                "audited plan"
            )

    @property
    def cursor_version(self) -> str:
        """Named on the audit so a mismatch is reportable, not only hashed."""
        return LOWER_EVIDENCE_CURSOR_VERSION

    def summary(self) -> dict[str, object]:
        return {
            "lower_evidence_audited": True,
            "lower_evidence_cursor_version": LOWER_EVIDENCE_CURSOR_VERSION,
            "preference_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
            "lower_evidence_cells": len(self.cells),
            "lower_evidence_unopenable": list(self.unopenable),
            "lower_evidence_audit_passes": self.passes,
            "lower_evidence_availability_digest": self.digest(),
        }


# --------------------------------------------------------------------------- #
# One lower series: one monotonic scan, bounded buffer
# --------------------------------------------------------------------------- #


class _SeriesScan:
    """One sealed lower series, read forwards exactly once.

    The iterator is created on first use and never recreated: a later
    decision continues the same scan. Candles that start before the current
    request's entry can never be wanted again -- requests are chronological
    -- so they are dropped, and reading stops as soon as one candle closes
    past the requested horizon, which proves the window is complete without
    reading the rest of the series.
    """

    def __init__(self, opener: SeriesOpener, instrument: str, timeframe: str) -> None:
        self._opener = opener
        self._instrument = instrument
        self._timeframe = timeframe
        self._candles: deque[OutcomeCandle] = deque()
        self._iterator: Iterator[OutcomeCandle] | None = None
        self._exhausted = False

    @property
    def buffered(self) -> int:
        return len(self._candles)

    def window(self, start: datetime, end: datetime) -> list[OutcomeCandle]:
        """Genuine sealed candles inside ``[start, end]``, and nothing else.

        The resolver decides whether they exactly reconstruct an ambiguous
        base candle or exactly tile a partial horizon; a short or
        discontinuous answer is evidence it is entitled to reject.
        """
        if self._iterator is None:
            self._iterator = self._opener(self._instrument, self._timeframe)
        while self._candles and self._candles[0].open_time < start:
            self._candles.popleft()
        while not self._exhausted and (
            not self._candles or self._candles[-1].close_time <= end
        ):
            candle = next(self._iterator, None)
            if candle is None:
                self._exhausted = True
                break
            if candle.open_time < start:
                # Already behind the request window and behind every future
                # one, so it is never buffered.
                continue
            self._candles.append(candle)
        return [candle for candle in self._candles if candle.close_time <= end]


class LowerEvidenceCursor:
    """The production finer-timeframe channel for **one** execution unit.

    One cursor serves one instrument and one base timeframe, holding one
    monotonic scan per sealed accepted lower timeframe. Calling it is the
    Stage-C request: it answers with real candles keyed by lower timeframe
    and makes no judgement about them.
    """

    def __init__(
        self,
        opener: SeriesOpener,
        instrument: str,
        base_timeframe: str,
        supplied: Sequence[str],
    ) -> None:
        self.instrument = instrument
        self.base_timeframe = base_timeframe
        self._supplied = tuple(supplied)
        self._scans = {
            timeframe: _SeriesScan(opener, instrument, timeframe)
            for timeframe in self._supplied
        }

    @property
    def supplied(self) -> tuple[str, ...]:
        return self._supplied

    @property
    def buffered(self) -> int:
        """Total retained candles. Bounded by the request window, not the
        series -- this is what the bounded-memory tests assert against."""
        return sum(scan.buffered for scan in self._scans.values())

    def require_for(self, instrument: str, base_timeframe: str) -> None:
        """A mis-wired cursor must fail, never quietly feed another cell.

        Lower candles carry their own symbol and timeframe, so the resolver
        would reject them -- but silently, as evidence insufficiency. This
        turns a wiring bug into an error instead of a lost resolution.
        """
        if self.instrument != instrument or self.base_timeframe != base_timeframe:
            raise LowerEvidenceError(
                f"lower-evidence cursor for {self.instrument}/{self.base_timeframe} "
                f"was given to {instrument}/{base_timeframe}"
            )

    def __call__(
        self, entry_time: datetime, expires_at: datetime
    ) -> Mapping[str, Sequence[OutcomeCandle]] | None:
        if not self._scans:
            return None
        evidence = {
            timeframe: scan.window(entry_time, expires_at)
            for timeframe, scan in self._scans.items()
        }
        return {
            timeframe: candles for timeframe, candles in evidence.items() if candles
        } or None


def unit_lower_evidence(
    base_timeframe: str, cursor: LowerEvidenceCursor | None
) -> dict[str, object]:
    """What one execution unit binds about its lower evidence.

    ``cursor is None`` means no production cursor was configured for this
    unit -- the honest statement that Stage C ran without finer evidence.
    Because this block is part of the unit's source identity, a unit sealed
    before the production cursor existed cannot resume as equivalent to one
    sealed with it.

    The accepted preference map is **not** duplicated here; the policy
    version that owns it is named instead.
    """
    return {
        "lower_evidence_cursor_version": (
            None if cursor is None else LOWER_EVIDENCE_CURSOR_VERSION
        ),
        "preference_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
        "accepted_lower_timeframes": list(LOWER_TIMEFRAME_PREFERENCE[base_timeframe]),
        "supplied_lower_timeframes": [] if cursor is None else list(cursor.supplied),
    }


@dataclass(frozen=True)
class LowerEvidenceProvider:
    """Builds one bounded cursor per execution unit, for either family.

    Holds no per-unit state itself: a cursor's monotonic scan is valid only
    inside the unit it was built for, so a new unit gets a new cursor.
    """

    audit: LowerEvidenceAudit
    openers: Mapping[str, SeriesOpener]
    #: The roots each family's reader was built over. **Operational context,
    #: never identity** -- it is never serialized anywhere, and exists only
    #: so a run can prove its evidence comes from the same physical roots
    #: the preflight verified.
    roots: Mapping[str, Path] = field(default_factory=dict)
    #: Set only by ``production_lower_evidence``. A provider's ``openers``,
    #: ``roots`` and ``audit`` are otherwise caller claims: anyone can copy a
    #: real audit next to readers that read something else. Only a
    #: production-origin provider may contribute to a COMPLETE result.
    origin: object = None

    @property
    def is_production(self) -> bool:
        return self.origin is _PRODUCTION_ORIGIN

    def availability(
        self, family: str, instrument: str, base_timeframe: str
    ) -> LowerEvidenceAvailability:
        return self.audit.availability_for(family, instrument, base_timeframe)

    def cursor(
        self, family: str, instrument: str, base_timeframe: str
    ) -> LowerEvidenceCursor:
        opener = self.openers.get(family)
        if opener is None:
            raise LowerEvidenceError(f"no lower-evidence reader for {family}")
        return LowerEvidenceCursor(
            opener,
            instrument,
            base_timeframe,
            self.availability(family, instrument, base_timeframe).sealed,
        )


# --------------------------------------------------------------------------- #
# The audit
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class FamilySource:
    """One asset family's reader, its base cells and its sealed sources.

    The two are deliberately separate. ``cells`` are the **base** cells an
    audit reports availability for -- the production replay universe.
    ``sources`` are every sealed series that may legitimately be *supplied*
    as lower evidence, which is the wider storage universe: a series that
    cannot be a replay base cell is still real sealed OHLC, and removing it
    from the evidence pool would narrow the accepted outcome policy for no
    reason. Empty ``sources`` means "the base cells are also the sources".
    """

    opener: SeriesOpener
    cells: tuple[tuple[str, str], ...]
    sources: tuple[tuple[str, str], ...] = ()

    @property
    def sealed(self) -> tuple[tuple[str, str], ...]:
        return self.sources or self.cells


def audit_lower_evidence(
    families: Mapping[str, FamilySource],
) -> LowerEvidenceAudit:
    """Record per-cell availability and prove every sealed series opens.

    Cheap on purpose: one candle is pulled from each distinct
    ``(instrument, lower timeframe)`` to prove the cursor can genuinely read
    it, which is 48 decoded lines over the accepted universe -- not a scan.
    Provider-free.
    """
    cells: dict[str, LowerEvidenceAvailability] = {}
    unopenable: list[str] = []
    for family, source in sorted(families.items()):
        sealed_by_instrument: dict[str, set[str]] = {}
        for instrument, timeframe in source.sealed:
            sealed_by_instrument.setdefault(instrument, set()).add(timeframe)
        probed: set[tuple[str, str]] = set()
        for instrument, timeframe in sorted(set(source.cells)):
            available = sealed_lower_timeframes(
                timeframe, sealed_by_instrument.get(instrument, set())
            )
            cells[f"{family}/{instrument}/{timeframe}"] = LowerEvidenceAvailability(
                accepted=tuple(LOWER_TIMEFRAME_PREFERENCE[timeframe]),
                sealed=available,
            )
            for lower in available:
                if (instrument, lower) in probed:
                    continue
                probed.add((instrument, lower))
                try:
                    next(source.opener(instrument, lower), None)
                except Exception:  # noqa: BLE001 -- any failure is unopenable
                    unopenable.append(f"{family}/{instrument}/{lower}")
    return LowerEvidenceAudit(cells=cells, unopenable=tuple(sorted(unopenable)))


def production_lower_evidence(
    cross_asset_root: Path,
    crypto_root: Path,
    *,
    cross_asset_family: str,
    crypto_family: str,
    cross_asset_cells: Sequence[tuple[str, str]] | None = None,
    cross_asset_sources: Sequence[tuple[str, str]] | None = None,
    crypto_cells: Sequence[tuple[str, str]],
    crypto_sources: Sequence[tuple[str, str]] | None = None,
) -> LowerEvidenceProvider:
    """The real production provider over the two verified sealed roots.

    Roots are operational context only: they never enter any identity, and
    the audit's digest is derived from policy and availability alone. The
    family labels are passed in rather than imported, so this module stays
    below both replay seams in the import graph.
    """
    sealed_cross = tuple(
        (key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS
    )
    declared_cross = (
        sealed_cross if cross_asset_cells is None else tuple(cross_asset_cells)
    )
    families = {
        cross_asset_family: FamilySource(
            cross_asset_opener(cross_asset_root),
            declared_cross,
            sealed_cross if cross_asset_sources is None else tuple(cross_asset_sources),
        ),
        crypto_family: FamilySource(
            crypto_opener(crypto_root),
            tuple(crypto_cells),
            () if crypto_sources is None else tuple(crypto_sources),
        ),
    }
    return LowerEvidenceProvider(
        audit=audit_lower_evidence(families),
        openers={family: source.opener for family, source in families.items()},
        roots={
            cross_asset_family: cross_asset_root.resolve(),
            crypto_family: crypto_root.resolve(),
        },
        origin=_PRODUCTION_ORIGIN,
    )
