"""Mechanical parity between the A10-owned resolver and the accepted,
frozen Phase 7 public resolver.

The accepted parity contract (design §9.3.1) requires exact agreement on
nine shared non-divergent cases over the legacy `M15`/`H1`/`H4` universe,
and permits exactly three intentional divergence classes:

1. first-class ``AMBIGUOUS``;
2. expanded ``M1``/``M5``/``M30``/``D1`` support;
3. partial-horizon resolution.

Phase 7 is imported through its **public** API only and is never
modified. Note that Phase 7's lower-timeframe candidates must come from
its frozen v1 map (`M15`/`H1`/`H4`), so the lower-timeframe parity cases
use `M15` evidence under an `H1` base -- the finest granularity both
resolvers can express.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.backtest.barriers import resolve_target
from app.backtest.models import Outcome
from app.historical_evaluation import TargetState, resolve_target_historical

from .helpers import EPSILON, ORIGIN, series

STOP = Decimal("90")
TARGET = Decimal("110")

_PHASE7_STATE = {
    Outcome.WIN: TargetState.TP_HIT,
    Outcome.LOSS: TargetState.SL_HIT,
    Outcome.EXPIRED: TargetState.EXPIRED,
    Outcome.INSUFFICIENT_DATA: TargetState.INSUFFICIENT_DATA,
}


def _expiry(base_tf: str, bars: int):
    from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[base_tf])
    return ORIGIN + (1 + bars) * interval - EPSILON


def _assert_parity(
    *,
    side: str = "BUY",
    stop: Decimal = STOP,
    target: Decimal = TARGET,
    base,
    base_timeframe: str = "H1",
    bars: int = 1,
    lower: dict[str, list] | None = None,
):
    """Run both resolvers on identical input and require the same semantic
    outcome, exit reference and occurrence timestamp."""
    expires_at = _expiry(base_timeframe, bars)
    lower = lower or {}

    legacy = resolve_target(
        side=side,
        stop=stop,
        target=target,
        series=base,
        entry_index=1,
        expires_at=expires_at,
        base_timeframe=base_timeframe,
        lower_candidates=tuple(lower.items()),
    )
    a10 = resolve_target_historical(
        side=side,
        stop=stop,
        target=target,
        series=base,
        entry_index=1,
        expires_at=expires_at,
        base_timeframe=base_timeframe,
        lower_series=lower,
    )

    assert _PHASE7_STATE[legacy.outcome] is a10.state
    assert legacy.exit_reference == a10.exit_reference
    assert legacy.occurred_at == a10.occurred_at
    assert legacy.resolution.value == a10.resolution.value
    return a10


# --------------------------------------------------------------------------- #
# The nine shared non-divergent cases
# --------------------------------------------------------------------------- #


def test_parity_1_buy_target_intrabar():
    base = series("H1", [("100", "100", "100", "100"), ("100", "115", "99", "112")])
    assert _assert_parity(base=base).state is TargetState.TP_HIT


def test_parity_2_sell_target_intrabar():
    base = series("H1", [("100", "100", "100", "100"), ("100", "101", "85", "88")])
    result = _assert_parity(side="SELL", stop=Decimal("110"), target=Decimal("90"), base=base)
    assert result.state is TargetState.TP_HIT


def test_parity_3_stop_intrabar():
    base = series("H1", [("100", "100", "100", "100"), ("100", "105", "88", "92")])
    assert _assert_parity(base=base).state is TargetState.SL_HIT


def test_parity_4_target_gap():
    base = series("H1", [("100", "100", "100", "100"), ("120", "125", "119", "124")])
    assert _assert_parity(base=base).state is TargetState.TP_HIT


def test_parity_5_stop_gap():
    base = series("H1", [("100", "100", "100", "100"), ("80", "82", "79", "81")])
    assert _assert_parity(base=base).state is TargetState.SL_HIT


def test_parity_6_expiration():
    base = series("H1", [("100", "100", "100", "100")] * 4)
    assert _assert_parity(base=base, bars=2).state is TargetState.EXPIRED


def test_parity_7_insufficient_data():
    base = series("H1", [("100", "100", "100", "100")] * 3)
    assert _assert_parity(base=base, bars=5).state is TargetState.INSUFFICIENT_DATA


def _ambiguous_base():
    return series("H1", [("100", "100", "100", "100"), ("100", "115", "85", "100")])


def _m15_cover(pattern):
    """Four M15 candles reconstructing the ambiguous H1 candle."""
    start = ORIGIN + timedelta(hours=1)
    return series("M15", pattern, start=start)


def test_parity_8_lower_timeframe_target_resolution():
    lower = _m15_cover(
        [
            ("100", "115", "100", "100"),
            ("100", "100", "85", "100"),
            ("100", "100", "100", "100"),
            ("100", "100", "100", "100"),
        ]
    )
    result = _assert_parity(base=_ambiguous_base(), lower={"M15": lower})
    assert result.state is TargetState.TP_HIT
    assert result.resolution.value == "LOWER_TIMEFRAME_TARGET"


def test_parity_9_lower_timeframe_stop_resolution():
    lower = _m15_cover(
        [
            ("100", "100", "85", "100"),
            ("100", "115", "100", "100"),
            ("100", "100", "100", "100"),
            ("100", "100", "100", "100"),
        ]
    )
    result = _assert_parity(base=_ambiguous_base(), lower={"M15": lower})
    assert result.state is TargetState.SL_HIT
    assert result.resolution.value == "LOWER_TIMEFRAME_STOP"


@pytest.mark.parametrize("base_tf", ["M15", "H1", "H4"])
def test_parity_across_the_shared_legacy_universe(base_tf):
    base = series(base_tf, [("100", "100", "100", "100"), ("100", "115", "99", "112")])
    _assert_parity(base=base, base_timeframe=base_tf)


# --------------------------------------------------------------------------- #
# Accepted divergence 1 -- explicit, test-isolated
# --------------------------------------------------------------------------- #


def test_divergence_unresolved_ambiguity_phase7_sl_first_vs_a10_ambiguous():
    base = _ambiguous_base()
    expires_at = _expiry("H1", 1)

    legacy = resolve_target(
        side="BUY",
        stop=STOP,
        target=TARGET,
        series=base,
        entry_index=1,
        expires_at=expires_at,
        base_timeframe="H1",
        lower_candidates=(),
    )
    a10 = resolve_target_historical(
        side="BUY",
        stop=STOP,
        target=TARGET,
        series=base,
        entry_index=1,
        expires_at=expires_at,
        base_timeframe="H1",
    )

    # Phase 7 collapses unknown ordering into a stop-first loss.
    assert legacy.outcome is Outcome.LOSS
    assert legacy.resolution.value == "AMBIGUOUS_SL_FIRST"
    # A10 reports it honestly and excludes it from TP-vs-SL.
    assert a10.state is TargetState.AMBIGUOUS
    assert a10.state is not TargetState.SL_HIT


def test_divergence_2_phase7_cannot_express_expanded_timeframes():
    """Phase 7 raises KeyError on a D1 ambiguity because its interval map is
    the frozen v1 three-timeframe map -- which is exactly why A10 owns its
    own resolver instead of modifying Phase 7."""
    base = series("D1", [("100", "100", "100", "100"), ("100", "115", "85", "100")])
    with pytest.raises(KeyError):
        resolve_target(
            side="BUY",
            stop=STOP,
            target=TARGET,
            series=base,
            entry_index=1,
            expires_at=_expiry("D1", 1),
            base_timeframe="D1",
            lower_candidates=(),
        )

    a10 = resolve_target_historical(
        side="BUY",
        stop=STOP,
        target=TARGET,
        series=base,
        entry_index=1,
        expires_at=_expiry("D1", 1),
        base_timeframe="D1",
    )
    assert a10.state is TargetState.AMBIGUOUS


# --------------------------------------------------------------------------- #
# Structural containment
# --------------------------------------------------------------------------- #


_PACKAGE = Path(__file__).resolve().parents[2] / "app" / "historical_evaluation"


def test_a10_never_depends_on_phase7_internals():
    """A10 must not import Phase 7 INTERNALS, must not use the frozen v1
    TIMEFRAME_SECONDS, and must not monkey-patch anything.

    One Phase 7 import is accepted by design: the stable **public**
    canonical Decimal serializer `app.backtest.canonical.canonical_decimal`,
    which A10B2A reuses rather than forking (accepted A10B2A scope §4).
    Everything else under `app.backtest` -- above all
    `app.backtest.barriers` and its private helpers -- remains forbidden.

    Only real import statements and executable lines are inspected; a
    docstring that *mentions* Phase 7 to explain why A10 owns its own
    resolver is documentation, not a dependency.
    """
    import ast
    import re

    allowed = {("app.backtest.canonical", "canonical_decimal")}

    for path in sorted(_PACKAGE.glob("*.py")):
        source = path.read_text()
        tree = ast.parse(source)

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if not node.module.startswith("app.backtest"):
                    continue
                for alias in node.names:
                    assert (node.module, alias.name) in allowed, (
                        f"{path.name} imports Phase 7 internals: "
                        f"{node.module}.{alias.name}"
                    )
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("app.backtest"), (
                        f"{path.name} imports Phase 7: {alias.name}"
                    )

        # Private Phase 7 helpers must never appear, under any spelling.
        for private in ("_scan", "_covering_slice", "_resolve_ambiguous"):
            assert f"barriers.{private}" not in source, f"{path.name} reaches into {private}"

        # Strip docstrings before scanning executable text.
        executable = source
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                executable = executable.replace(node.value, "")

        assert not re.search(r"\bTIMEFRAME_SECONDS\b", executable), (
            f"{path.name} uses the frozen v1 TIMEFRAME_SECONDS instead of _V2"
        )
        assert "monkeypatch" not in executable, path.name
        assert "setattr(" not in executable, path.name

    # The resolver must positively use the accepted v2 interval map.
    assert "TIMEFRAME_SECONDS_V2" in (_PACKAGE / "outcomes.py").read_text()


# --------------------------------------------------------------------------- #
# D134 P2-2 -- representative cross-timeframe parity matrix
#
# The nine required cases above are retained unchanged. This matrix proves
# the shared non-divergent behaviour is not accidentally H1-specific, by
# re-running the SAME five behaviours against the public Phase 7 resolver
# on each legacy base timeframe. BUY/SELL mirror coverage already exists,
# so this deliberately avoids a Cartesian explosion.
# --------------------------------------------------------------------------- #

_LEGACY_TIMEFRAMES = ["M15", "H1", "H4"]


@pytest.mark.parametrize("base_tf", _LEGACY_TIMEFRAMES)
def test_matrix_target_intrabar(base_tf):
    base = series(base_tf, [("100", "100", "100", "100"), ("100", "115", "99", "112")])
    assert _assert_parity(base=base, base_timeframe=base_tf).state is TargetState.TP_HIT


@pytest.mark.parametrize("base_tf", _LEGACY_TIMEFRAMES)
def test_matrix_target_gap(base_tf):
    base = series(base_tf, [("100", "100", "100", "100"), ("120", "125", "119", "124")])
    result = _assert_parity(base=base, base_timeframe=base_tf)
    assert result.state is TargetState.TP_HIT
    assert result.resolution.value == "TARGET_GAP_CAPPED"


@pytest.mark.parametrize("base_tf", _LEGACY_TIMEFRAMES)
def test_matrix_stop_gap(base_tf):
    base = series(base_tf, [("100", "100", "100", "100"), ("80", "82", "79", "81")])
    result = _assert_parity(base=base, base_timeframe=base_tf)
    assert result.state is TargetState.SL_HIT
    assert result.resolution.value == "STOP_GAP"


@pytest.mark.parametrize("base_tf", _LEGACY_TIMEFRAMES)
def test_matrix_expiration(base_tf):
    base = series(base_tf, [("100", "100", "100", "100")] * 4)
    assert _assert_parity(base=base, base_timeframe=base_tf, bars=2).state is TargetState.EXPIRED


@pytest.mark.parametrize("base_tf", _LEGACY_TIMEFRAMES)
def test_matrix_insufficient_data(base_tf):
    base = series(base_tf, [("100", "100", "100", "100")] * 3)
    result = _assert_parity(base=base, base_timeframe=base_tf, bars=5)
    assert result.state is TargetState.INSUFFICIENT_DATA


def test_matrix_compares_against_the_live_public_resolver():
    """Guard: parity must run the real Phase 7 resolver, never compare
    against copied expected constants."""
    import ast
    from pathlib import Path

    source = Path(__file__).read_text()
    calls = [
        node.func.id
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    ]
    assert "resolve_target" in calls, "parity tests must invoke the public Phase 7 resolver"
