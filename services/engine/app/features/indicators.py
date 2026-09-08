"""Pure, causal indicator math over ``list[float]`` inputs.

Every function returns a list the same length as its input, aligned by index,
with ``None`` for warm-up / undefined positions. No function ever looks at an
index greater than the one it is computing (no lookahead). Formula conventions
are fixed by ``docs/FEATURE_SPEC.md`` (VSignal, not any TA library).
"""

from __future__ import annotations

from collections.abc import Sequence
from math import sqrt

FloatSeq = Sequence[float]
OptFloat = float | None


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _pop_std(values: Sequence[float]) -> float:
    m = _mean(values)
    return sqrt(sum((x - m) ** 2 for x in values) / len(values))


# --------------------------------------------------------------------------- #
# Trend: EMA
# --------------------------------------------------------------------------- #

def ema_series(closes: FloatSeq, period: int) -> list[OptFloat]:
    """Recursive EMA seeded with the simple mean of the first ``period`` closes.

    ``None`` for indices ``0 .. period-2``; first value at index ``period-1``.
    """
    n = len(closes)
    out: list[OptFloat] = [None] * n
    if n < period:
        return out
    alpha = 2.0 / (period + 1)
    prev = _mean(closes[:period])
    out[period - 1] = prev
    for t in range(period, n):
        prev = alpha * closes[t] + (1 - alpha) * prev
        out[t] = prev
    return out


def normalized_slope(series: Sequence[OptFloat]) -> list[OptFloat]:
    """``series_t / series_(t-1) - 1``; ``None`` unless both defined and prev != 0."""
    n = len(series)
    out: list[OptFloat] = [None] * n
    for t in range(1, n):
        cur, prv = series[t], series[t - 1]
        if cur is not None and prv is not None and prv != 0:
            out[t] = cur / prv - 1
    return out


def ratio_minus_one(numerators: FloatSeq, denominators: Sequence[OptFloat]) -> list[OptFloat]:
    """``num_t / den_t - 1``; ``None`` unless ``den_t`` is defined and non-zero."""
    n = len(numerators)
    out: list[OptFloat] = [None] * n
    for t in range(n):
        den = denominators[t]
        if den is not None and den != 0:
            out[t] = numerators[t] / den - 1
    return out


# --------------------------------------------------------------------------- #
# Momentum: Wilder RSI
# --------------------------------------------------------------------------- #

def _rsi_from(avg_gain: float, avg_loss: float) -> float:
    if avg_gain == 0 and avg_loss == 0:
        return 50.0
    if avg_loss == 0:
        return 100.0
    if avg_gain == 0:
        return 0.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def rsi_series(closes: FloatSeq, period: int = 14) -> list[OptFloat]:
    """Wilder RSI. First value at index ``period`` (needs ``period`` changes)."""
    n = len(closes)
    out: list[OptFloat] = [None] * n
    if n < period + 1:
        return out
    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, n)]
    losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, n)]
    avg_gain = _mean(gains[:period])
    avg_loss = _mean(losses[:period])
    out[period] = _rsi_from(avg_gain, avg_loss)
    for t in range(period + 1, n):
        avg_gain = (avg_gain * (period - 1) + gains[t - 1]) / period
        avg_loss = (avg_loss * (period - 1) + losses[t - 1]) / period
        out[t] = _rsi_from(avg_gain, avg_loss)
    return out


# --------------------------------------------------------------------------- #
# Volatility: True Range, Wilder ATR
# --------------------------------------------------------------------------- #

def true_range_series(highs: FloatSeq, lows: FloatSeq, closes: FloatSeq) -> list[float]:
    """``TR_0 = high_0 - low_0``; thereafter the classic 3-term max."""
    n = len(highs)
    out = [highs[0] - lows[0]]
    for t in range(1, n):
        prev_close = closes[t - 1]
        out.append(
            max(
                highs[t] - lows[t],
                abs(highs[t] - prev_close),
                abs(lows[t] - prev_close),
            )
        )
    return out


def wilder_rma(values: FloatSeq, period: int = 14) -> list[OptFloat]:
    """Wilder running average: arithmetic-mean seed at index ``period-1``,
    then ``rma_t = (rma_(t-1) * (period-1) + value_t) / period``.
    """
    n = len(values)
    out: list[OptFloat] = [None] * n
    if n < period:
        return out
    prev = _mean(values[:period])
    out[period - 1] = prev
    for t in range(period, n):
        prev = (prev * (period - 1) + values[t]) / period
        out[t] = prev
    return out


def atr_pct_series(atr: Sequence[OptFloat], closes: FloatSeq) -> list[OptFloat]:
    n = len(closes)
    out: list[OptFloat] = [None] * n
    for t in range(n):
        a = atr[t]
        if a is not None and closes[t] != 0:
            out[t] = a / closes[t]
    return out


# --------------------------------------------------------------------------- #
# Trend strength: Wilder ADX / +DI / -DI
# --------------------------------------------------------------------------- #

def adx_series(
    highs: FloatSeq, lows: FloatSeq, closes: FloatSeq, period: int = 14
) -> tuple[list[OptFloat], list[OptFloat], list[OptFloat]]:
    """Return ``(adx14, plus_di14, minus_di14)``.

    +DI/-DI first at index ``period-1`` (13); ADX first at index ``2*period-2``
    (26) using an arithmetic-mean seed over the first ``period`` DX values.
    """
    n = len(highs)
    adx: list[OptFloat] = [None] * n
    plus_di: list[OptFloat] = [None] * n
    minus_di: list[OptFloat] = [None] * n
    if n == 0:
        return adx, plus_di, minus_di

    plus_dm = [0.0] * n
    minus_dm = [0.0] * n
    for t in range(1, n):
        up_move = highs[t] - highs[t - 1]
        down_move = lows[t - 1] - lows[t]
        plus_dm[t] = up_move if (up_move > down_move and up_move > 0) else 0.0
        minus_dm[t] = down_move if (down_move > up_move and down_move > 0) else 0.0

    tr = true_range_series(highs, lows, closes)
    sm_tr = wilder_rma(tr, period)
    sm_pdm = wilder_rma(plus_dm, period)
    sm_mdm = wilder_rma(minus_dm, period)

    dx: list[OptFloat] = [None] * n
    for t in range(period - 1, n):
        if sm_tr[t] == 0:
            pdi = mdi = 0.0
        else:
            pdi = 100.0 * sm_pdm[t] / sm_tr[t]
            mdi = 100.0 * sm_mdm[t] / sm_tr[t]
        plus_di[t] = pdi
        minus_di[t] = mdi
        denom = pdi + mdi
        dx[t] = 0.0 if denom == 0 else 100.0 * abs(pdi - mdi) / denom

    first_dx = period - 1
    adx_first = first_dx + period - 1  # 26 for period=14
    if n > adx_first:
        seed_window = [dx[i] for i in range(first_dx, first_dx + period)]
        prev = _mean(seed_window)  # all entries are finite floats here
        adx[adx_first] = prev
        for t in range(adx_first + 1, n):
            prev = (prev * (period - 1) + dx[t]) / period
            adx[t] = prev
    return adx, plus_di, minus_di


# --------------------------------------------------------------------------- #
# Volatility: Bollinger 20 / 2 (population std), rolling return volatility
# --------------------------------------------------------------------------- #

def bollinger_series(
    closes: FloatSeq, period: int = 20, mult: float = 2.0
) -> tuple[list[OptFloat], list[OptFloat], list[OptFloat], list[OptFloat], list[OptFloat]]:
    """Return ``(middle, upper, lower, position, width)``.

    Window is the latest ``period`` closes including the current one; std is
    population (``ddof=0``). ``position`` = 0.5 when ``upper == lower``;
    ``width`` = ``None`` when ``middle == 0``.
    """
    n = len(closes)
    mid: list[OptFloat] = [None] * n
    up: list[OptFloat] = [None] * n
    low: list[OptFloat] = [None] * n
    pos: list[OptFloat] = [None] * n
    wid: list[OptFloat] = [None] * n
    for t in range(period - 1, n):
        window = closes[t - period + 1 : t + 1]
        m = _mean(window)
        sigma = _pop_std(window)
        u = m + mult * sigma
        lo = m - mult * sigma
        mid[t] = m
        up[t] = u
        low[t] = lo
        pos[t] = 0.5 if u == lo else (closes[t] - lo) / (u - lo)
        wid[t] = None if m == 0 else (u - lo) / m
    return mid, up, low, pos, wid


def one_bar_returns(closes: FloatSeq) -> list[OptFloat]:
    """``r_t = close_t / close_(t-1) - 1``; ``r_0 = None``; ``None`` if prev == 0."""
    n = len(closes)
    out: list[OptFloat] = [None] * n
    for t in range(1, n):
        if closes[t - 1] != 0:
            out[t] = closes[t] / closes[t - 1] - 1
    return out


def return_volatility_series(closes: FloatSeq, period: int = 20) -> list[OptFloat]:
    """Population std of the latest ``period`` one-bar returns (incl. current).

    First value at index ``period`` (needs ``period`` returns / ``period+1``
    closes). ``None`` if any return in the window is undefined.
    """
    n = len(closes)
    returns = one_bar_returns(closes)
    out: list[OptFloat] = [None] * n
    for t in range(period, n):
        window = returns[t - period + 1 : t + 1]
        if any(r is None for r in window):
            continue
        out[t] = _pop_std([r for r in window if r is not None])
    return out


# --------------------------------------------------------------------------- #
# Causal market structure (prior candles only)
# --------------------------------------------------------------------------- #

def structure_series(
    highs: FloatSeq, lows: FloatSeq, closes: FloatSeq, lookback: int = 20
) -> tuple[
    list[OptFloat], list[OptFloat], list[OptFloat], list[OptFloat], list[bool], list[bool]
]:
    """Return ``(structure_high, structure_low, dist_high, dist_low,
    breakout_high, breakdown_low)``.

    The structure window is the ``lookback`` candles **before** ``t`` — the
    current candle is excluded. Warm-up: highs/lows/distances ``None``, flags
    ``False``.
    """
    n = len(highs)
    s_high: list[OptFloat] = [None] * n
    s_low: list[OptFloat] = [None] * n
    d_high: list[OptFloat] = [None] * n
    d_low: list[OptFloat] = [None] * n
    brk_up = [False] * n
    brk_dn = [False] * n
    for t in range(lookback, n):
        prior_high = max(highs[t - lookback : t])
        prior_low = min(lows[t - lookback : t])
        s_high[t] = prior_high
        s_low[t] = prior_low
        c = closes[t]
        if c != 0:
            d_high[t] = (prior_high - c) / c
            d_low[t] = (c - prior_low) / c
        brk_up[t] = c > prior_high
        brk_dn[t] = c < prior_low
    return s_high, s_low, d_high, d_low, brk_up, brk_dn


# --------------------------------------------------------------------------- #
# Volume
# --------------------------------------------------------------------------- #

def volume_change_series(volumes: FloatSeq) -> list[OptFloat]:
    """``volume_t / volume_(t-1) - 1``; ``None`` for index 0 or when prev == 0."""
    n = len(volumes)
    out: list[OptFloat] = [None] * n
    for t in range(1, n):
        if volumes[t - 1] != 0:
            out[t] = volumes[t] / volumes[t - 1] - 1
    return out


def volume_zscore_series(volumes: FloatSeq, period: int = 20) -> list[OptFloat]:
    """z-score of the current volume vs the ``period`` prior volumes (current
    excluded). First at index ``period``. ``None`` when the baseline std is 0.
    """
    n = len(volumes)
    out: list[OptFloat] = [None] * n
    for t in range(period, n):
        baseline = volumes[t - period : t]
        sigma = _pop_std(baseline)
        if sigma == 0:
            continue
        out[t] = (volumes[t] - _mean(baseline)) / sigma
    return out


# --------------------------------------------------------------------------- #
# Returns
# --------------------------------------------------------------------------- #

def return_k_series(closes: FloatSeq, k: int) -> list[OptFloat]:
    """``close_t / close_(t-k) - 1``; first at index ``k``; ``None`` if denom 0."""
    n = len(closes)
    out: list[OptFloat] = [None] * n
    for t in range(k, n):
        if closes[t - k] != 0:
            out[t] = closes[t] / closes[t - k] - 1
    return out
