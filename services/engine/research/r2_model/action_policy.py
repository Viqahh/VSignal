"""§17-19 directional action score, frozen retention policies, and the
strict ``directional_hit`` semantics. An abstaining predictive policy only
— never trading P&L, never a calibrated confidence."""

from __future__ import annotations

from collections.abc import Sequence
from math import sqrt

import numpy as np

from research.r2_dataset.schema import R2DatasetRow

from .protocol import CLASS_TO_INT

_BUY = CLASS_TO_INT["BUY"]
_SELL = CLASS_TO_INT["SELL"]
_NO_TRADE = CLASS_TO_INT["NO_TRADE"]

_Z_95 = 1.959963984540054


def predicted_classes(y_proba: np.ndarray) -> np.ndarray:
    """``argmax`` with the frozen class-order tie-break: ``R2_CLASS_ORDER``
    columns are laid out ``(BUY, SELL, NO_TRADE)``, and ``numpy.argmax``
    already returns the first-occurring maximum on a tie."""
    return np.argmax(y_proba, axis=1)


def directional_margins(y_proba: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Returns ``(predicted_class, directional_margin, eligible)``.
    ``directional_margin`` is ``NaN`` and ``eligible`` is ``False`` for a
    row predicted ``NO_TRADE`` — it is never action-eligible."""
    predicted = predicted_classes(y_proba)
    n = len(predicted)
    idx = np.arange(n)
    p_pred = y_proba[idx, predicted]

    opposite = np.where(predicted == _BUY, _SELL, np.where(predicted == _SELL, _BUY, -1))
    eligible = opposite >= 0
    p_opposite = np.where(eligible, y_proba[idx, np.clip(opposite, 0, None)], -np.inf)
    p_no_trade = y_proba[:, _NO_TRADE]

    margin = p_pred - np.maximum(p_opposite, p_no_trade)
    margin = np.where(eligible, margin, np.nan)
    return predicted, margin, eligible


def train_cutoff(train_margins: np.ndarray, retention_fraction: float) -> float:
    """``numpy.quantile(train_directional_margins, 1 - retention_fraction,
    method="higher")`` over TRAIN's *eligible* (BUY/SELL-predicted) rows
    only. Never fit from validation predictions."""
    return float(np.quantile(train_margins, 1 - retention_fraction, method="higher"))


def select_validation(
    predicted: np.ndarray, margin: np.ndarray, eligible: np.ndarray, cutoff: float,
) -> np.ndarray:
    """A validation row is selected only if its argmax is BUY/SELL and its
    directional_margin is at/above the frozen TRAIN-derived cutoff."""
    with np.errstate(invalid="ignore"):
        return eligible & (margin >= cutoff)


def wilson_interval(
    successes: int, n: int, *, z: float = _Z_95,
) -> tuple[float | None, float | None]:
    if n == 0:
        return None, None
    phat = successes / n
    denom = 1 + z * z / n
    center = phat + z * z / (2 * n)
    half_width = z * sqrt(phat * (1 - phat) / n + z * z / (4 * n * n))
    lower = (center - half_width) / denom
    upper = (center + half_width) / denom
    return max(0.0, lower), min(1.0, upper)


def _breakdown(rows: Sequence[R2DatasetRow], hits: np.ndarray, key) -> dict:
    groups: dict[str, list[int]] = {}
    for r, hit in zip(rows, hits, strict=True):
        groups.setdefault(key(r), []).append(int(hit))
    out = {}
    for k, values in sorted(groups.items()):
        n = len(values)
        s = sum(values)
        lo, hi = wilson_interval(s, n)
        out[k] = {"selected_count": n, "directional_hit_rate": s / n if n else None,
                  "wilson_lower": lo, "wilson_upper": hi}
    return out


def selected_metrics(
    *, val_rows: list[R2DatasetRow], predicted: np.ndarray, y_true: np.ndarray,
    selected: np.ndarray,
) -> dict:
    """§19 selected-validation-subset metrics. ``directional_hit`` is
    strict: a selected true-``NO_TRADE`` row is always a miss, never a
    successful direction call."""
    sel_predicted = predicted[selected]
    sel_true = y_true[selected]
    selected_rows = [r for r, s in zip(val_rows, selected, strict=True) if s]

    n_selected = int(selected.sum())
    n_total = int(len(selected))

    hits = (
        ((sel_predicted == _BUY) & (sel_true == _BUY))
        | ((sel_predicted == _SELL) & (sel_true == _SELL))
    ).astype(int)
    n_hits = int(hits.sum())

    true_no_trade_mask = sel_true == _NO_TRADE
    n_true_no_trade = int(true_no_trade_mask.sum())

    non_no_trade_mask = ~true_no_trade_mask
    directional_only_accuracy = (
        float(hits[non_no_trade_mask].mean()) if non_no_trade_mask.any() else None
    )

    lower, upper = wilson_interval(n_hits, n_selected)

    def year_of(r: R2DatasetRow) -> str:
        return str(r.analysis_open_time.year)

    # index-aware breakdown by predicted side
    side_labels = ["BUY" if p == _BUY else "SELL" for p in sel_predicted]
    side_groups: dict[str, list[int]] = {}
    for label, hit in zip(side_labels, hits, strict=True):
        side_groups.setdefault(label, []).append(int(hit))
    by_predicted_side = {}
    for k, values in sorted(side_groups.items()):
        n = len(values)
        s = sum(values)
        lo, hi = wilson_interval(s, n)
        by_predicted_side[k] = {"selected_count": n, "directional_hit_rate": s / n if n else None,
                                 "wilson_lower": lo, "wilson_upper": hi}

    return {
        "selected_count": n_selected,
        "actual_retention_rate": n_selected / n_total if n_total else None,
        "predicted_BUY_count": int((sel_predicted == _BUY).sum()),
        "predicted_SELL_count": int((sel_predicted == _SELL).sum()),
        "true_BUY_count": int((sel_true == _BUY).sum()),
        "true_SELL_count": int((sel_true == _SELL).sum()),
        "true_NO_TRADE_count": n_true_no_trade,
        "directional_hit_count": n_hits,
        "directional_hit_rate": n_hits / n_selected if n_selected else None,
        "directional_only_accuracy": directional_only_accuracy,
        "NO_TRADE_contamination_rate": n_true_no_trade / n_selected if n_selected else None,
        "wilson_lower": lower,
        "wilson_upper": upper,
        "by_symbol": _breakdown(selected_rows, hits, lambda r: r.symbol),
        "by_timeframe": _breakdown(selected_rows, hits, lambda r: r.timeframe),
        "by_predicted_side": by_predicted_side,
        "by_year": _breakdown(selected_rows, hits, year_of),
    }
