"""Deterministic provider-facing request construction for Chart Review.

The request contains only versioned metadata, positioning constraints, the
image envelope (metadata only — no raw bytes), optional user-selected
symbol/timeframe labels, and the required output-section schema — never
internal Python object reprs, secrets, or research code/results.
"""

from __future__ import annotations

from pydantic import BaseModel

from .image import ChartImageInput
from .models import (
    CHART_READING_SCHEMA_VERSION,
    CHART_REVIEW_CONTRACT_VERSION,
    CHART_REVIEW_PROMPT_VERSION,
)

#: Required raw output sections — matches `ChartReading`.
REQUIRED_OUTPUT_SECTIONS: tuple[str, ...] = (
    "readable",
    "visible_symbol",
    "visible_timeframe",
    "visible_timestamp",
    "visible_current_price",
    "visible_price_levels",
    "trend_structure",
    "support_candidates",
    "resistance_candidates",
    "visible_indicators",
    "annotations",
    "limitations",
    # chart-reading-schema-v0.2 (A2C) structured interpretation.
    "market_structure",
    "level_zones",
    "indicator_readings",
    "conditional_scenarios",
)

#: Mandatory prompt constraints — deterministic, never provider-specific.
PROMPT_CONSTRAINTS: tuple[str, ...] = (
    "extract only what is visibly present in the supplied chart image",
    "do not predict future price",
    "do not claim profitability",
    "do not produce a confidence, probability, or win-rate value",
    "you do not decide final reconciliation status; report only what you observe",
    "do not manufacture a missing field; leave it null/empty instead",
    "report extraction limitations qualitatively, never as a numeric score",
    # A2C interpretation constraints. The schema enforces each of these
    # mechanically as well; stating them here is what lets a cooperative
    # model comply instead of being rejected.
    "every structural, zone, indicator or scenario claim must cite visible evidence",
    "return null or an empty array rather than inferring an interpretation"
    " you cannot ground in the image",
    "interpret an indicator only when its value is actually legible on screen",
    "a conditional scenario is an educational observation of what the chart"
    " would have to do, not a forecast and never a trade recommendation",
    "state both the trigger and the invalidation condition for every scenario",
    "never rank scenarios or imply one is more likely than the other",
)


class ChartVisionProviderRequest(BaseModel):
    model_config = {"frozen": True}

    contract_version: str
    prompt_version: str
    schema_version: str

    positioning_constraints: tuple[str, ...]

    #: Image envelope reference only — no raw bytes ever cross into this
    #: request model.
    image: ChartImageInput

    #: Non-binding product-conveyed hints of what the user intended, e.g.
    #: the server-selected symbol/timeframe. These must never be treated as
    #: if the AI actually read them from the image — `visible_symbol`/
    #: `visible_timeframe` on the response remain the AI's own claim.
    user_selected_symbol: str | None = None
    user_selected_timeframe: str | None = None

    required_output_sections: tuple[str, ...]


def build_chart_vision_request(
    image: ChartImageInput,
    *,
    user_selected_symbol: str | None = None,
    user_selected_timeframe: str | None = None,
) -> ChartVisionProviderRequest:
    return ChartVisionProviderRequest(
        contract_version=CHART_REVIEW_CONTRACT_VERSION,
        prompt_version=CHART_REVIEW_PROMPT_VERSION,
        schema_version=CHART_READING_SCHEMA_VERSION,
        positioning_constraints=PROMPT_CONSTRAINTS,
        image=image,
        user_selected_symbol=user_selected_symbol,
        user_selected_timeframe=user_selected_timeframe,
        required_output_sections=REQUIRED_OUTPUT_SECTIONS,
    )
