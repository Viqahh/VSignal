"use client";

import type { CrossAssetAnalysis } from "../../lib/contracts/crossAssetAnalysis";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { crossAssetProviderLabel } from "../../lib/product/crossAssetCopy";
import { STRATEGY_FAMILY_LABEL, TRADING_STYLE_LABEL } from "../../lib/product/v3Constants";
import { DecisionHeader } from "../ui/DecisionHeader";
import { Notice } from "../ui/Notice";
import { DefinitionRow, Metric, Stat } from "../ui/Stat";
import { StructuredExplanationSectionsView } from "../analysis/ExplanationPanel";
import { WhySignal, type EvidenceItem } from "../analysis/WhySignal";
import { Button } from "../ui/Button";
import { Skeleton } from "../ui/Skeleton";

const INDICATOR_LABEL: Record<string, string> = {
  MA20_RELATION: "Price vs MA20",
  MA50_RELATION: "MA20 vs MA50",
  MA20_SLOPE: "MA20 Slope",
  MOMENTUM10: "10-Period Momentum",
  RSI14: "RSI (14)",
  ZSCORE20: "Z-Score (20)",
  RANGE_BREAKOUT20: "Price vs 20-Period Range",
  VOLATILITY20: "20-Period Volatility",
  DRAWDOWN20: "20-Period Drawdown",
  ATR14: "ATR (14)",
};

const BIAS_LABEL = {
  BULLISH: "Bullish",
  BEARISH: "Bearish",
  NEUTRAL: "Neutral",
} as const;

const FALLBACK_EVIDENCE_LABEL: Record<string, string> = {
  MA20_RELATION: "Price relative to the 20-period moving average",
  MA50_RELATION: "The short-term and medium-term moving averages",
  MA20_SLOPE: "The 20-period moving-average slope",
  MOMENTUM10: "Ten-period momentum",
  RSI14: "RSI (14)",
  ZSCORE20: "The 20-period deviation score",
  RANGE_BREAKOUT20: "Price relative to the recent 20-period range",
  VOLATILITY20: "Twenty-period volatility",
  DRAWDOWN20: "Twenty-period drawdown",
  ATR14: "ATR (14)",
};

function fallbackSentence(indicator: string, bias: keyof typeof BIAS_LABEL): string {
  const label = FALLBACK_EVIDENCE_LABEL[indicator] ?? "This indicator";
  const interpretation = {
    BULLISH: "supports a bullish bias",
    BEARISH: "supports a bearish bias",
    NEUTRAL: "is currently neutral",
  }[bias];
  return `${label} ${interpretation}.`;
}

function priceDecimals(instrument: string): number {
  if (instrument === "USDJPY") return 3;
  if (["SPX", "DJI", "NDX", "DAX40", "XAUUSD", "WTIUSD", "BRENTUSD"].includes(instrument)) return 2;
  if (instrument === "XAGUSD") return 4;
  return 5;
}

function indicatorValue(analysis: CrossAssetAnalysis, indicator: string, value: string): string {
  if (indicator === "RSI14" || indicator === "ZSCORE20") {
    return formatDecimalOrDash(value, { maxDecimals: 2 });
  }
  if (indicator === "ATR14" || indicator === "RANGE_BREAKOUT20") {
    return formatDecimalOrDash(value, { maxDecimals: priceDecimals(analysis.instrument) });
  }
  return formatDecimalOrDash(value, { maxDecimals: 4 });
}

function price(analysis: CrossAssetAnalysis, value: string | null): string {
  return formatDecimalOrDash(value, { maxDecimals: priceDecimals(analysis.instrument) });
}

function TechnicalSignal({ score, direction, bias, referenceOnly }: { score: number; direction: string; bias: string; referenceOnly: boolean }) {
  return (
    <>
      <div className="vs-setup">
        <span className="vs-setup__group">
          <span className="vs-setup__label">Technical Direction</span>
          <span className="vs-badge" data-direction={direction} data-testid="cross-signal-direction">
            {direction}
          </span>
        </span>
        <span className="vs-setup__group">
          <span className="vs-setup__label">Market Bias</span>
          <span className="vs-setup__value" data-testid="cross-market-bias">
            {bias}
          </span>
        </span>
      </div>
      <p className="vs-disclosure" data-testid="cross-score-threshold">
        {referenceOnly ? "Reference-series score" : "Score"} {score > 0 ? `+${score}` : score} · BUY ≥ +3 · SELL ≤ −3
      </p>
    </>
  );
}

export function CrossAssetResultView({
  analysis,
  mode = "advanced",
  explanationState = "success",
  onRetryExplanation,
}: {
  analysis: CrossAssetAnalysis;
  mode?: "quick" | "advanced";
  explanationState?: "idle" | "loading" | "success" | "error";
  onRetryExplanation?: () => void;
}) {
  const actionable = analysis.direction !== "NO_TRADE";
  const score = analysis.indicators.reduce((total, item) => total + item.score, 0);
  const technicalDirection = score >= 3 ? "BUY" : score <= -3 ? "SELL" : "NO_TRADE";
  const marketBias = score > 0 ? "BULLISH" : score < 0 ? "BEARISH" : "NEUTRAL";
  const decisionExplanation = technicalDirection === "NO_TRADE"
    ? `Score ${score} does not meet the BUY (+3) or SELL (−3) threshold.`
    : `Technical ${technicalDirection} met the score threshold, but valid risk levels could not be created.`;
  const observation = analysis.latest_observation.includes("T")
    ? formatUtcTimestamp(analysis.latest_observation)
    : analysis.latest_observation;
  const dataLabel = analysis.data_shape === "OHLC" ? analysis.timeframe ?? "—" : "Daily reference";
  const fallbackPoints = analysis.indicators
    .filter(
      (item) =>
        analysis.data_shape !== "DAILY_REFERENCE" ||
        !/ATR|RANGE_BREAKOUT/i.test(item.indicator),
    )
    .map((item) => fallbackSentence(item.indicator, item.bias));
  const referenceOnly = analysis.data_shape === "DAILY_REFERENCE";
  // The same indicator rows the card already rendered, normalised for the
  // shared "Why This Signal?" presentation. Label and value come from this
  // surface's existing vocabulary; the score is the contract's own.
  const evidenceItems: EvidenceItem[] = analysis.indicators.map((item) => ({
    id: item.indicator,
    score: item.score,
    label: INDICATOR_LABEL[item.indicator] ?? item.indicator,
    // No detail sentence here on purpose. `fallbackSentence` already
    // supplies exactly these words to the deterministic-fallback AI
    // explanation below, and printing them in both places put the same
    // sentence on the page twice. The indicator's readable name, its
    // group (supports / argues against) and its signed score carry the
    // meaning without the repetition.
    diagnostic: `${indicatorValue(analysis, item.indicator, item.value)} · ${BIAS_LABEL[item.bias]} · score ${item.score}`,
  }));
  const unsafeReferenceClaim = /OHLC|ATR|wick|candle|candlestick|breakout/i;
  const safeText = (value: string | undefined) =>
    value && (!referenceOnly || !unsafeReferenceClaim.test(value)) ? value : undefined;
  const structured = analysis.explanation.sections;
  const explanationSections = structured
    ? {
        market_context: safeText(structured.market_context),
        why_technical_bias_exists: safeText(structured.why_technical_bias_exists),
        supporting_evidence: structured.supporting_evidence.filter(
          (item) => !referenceOnly || !unsafeReferenceClaim.test(item.statement),
        ),
        contradicting_evidence: structured.contradicting_evidence.filter(
          (item) => !referenceOnly || !unsafeReferenceClaim.test(item.statement),
        ),
        risk_invalidation: safeText(structured.risk_invalidation),
        what_would_change_interpretation: safeText(
          structured.what_would_change_interpretation,
        ),
        limitations: structured.limitations.filter(
          (item) => !referenceOnly || !unsafeReferenceClaim.test(item),
        ),
      }
    : {
        market_context:
          analysis.explanation.status === "DETERMINISTIC_FALLBACK"
            ? `${analysis.instrument} is in a ${analysis.market_state.toLowerCase().replaceAll("_", " ")} market state using ${dataLabel.toLowerCase()} data.`
            : undefined,
        why_technical_bias_exists:
          analysis.explanation.status === "GENERATED"
            ? analysis.explanation.summary
            : `${analysis.instrument} has a ${marketBias.toLowerCase()} market bias (score ${score}) and a ${technicalDirection} technical direction. Final decision: ${analysis.direction}.`,
        supporting_evidence: (
          analysis.explanation.status === "GENERATED"
            ? analysis.explanation.points.filter(
                (point) => !referenceOnly || !unsafeReferenceClaim.test(point),
              )
            : fallbackPoints
        ).map((statement) => ({ statement })),
        risk_invalidation: actionable
          ? "Reference levels are shown in Final Trade Decision & Risk."
          : undefined,
        limitations: [
          "This explanation is non-authoritative and cannot change the technical signal, final decision, or risk levels.",
        ],
      };

  return (
    <div className="vs-stack" data-testid="cross-asset-analysis-result">
      {/*
        The same decision the risk card below states, restated at the top.
        No price is repeated here: the cross-asset contract carries no
        risk/reward ratio, so none is shown rather than derived.
      */}
      <DecisionHeader
        testIdPrefix="cross-decision-header"
        symbol={analysis.instrument}
        decision={analysis.direction}
        meta={[
          dataLabel,
          TRADING_STYLE_LABEL[analysis.style],
          STRATEGY_FAMILY_LABEL[analysis.strategy_used],
        ]}
        freshnessLabel={
          referenceOnly ? "Latest Reference Date" : "Last Closed Bar (Open Time, UTC)"
        }
        freshness={observation}
        freshnessValueTestId="cross-data-observation"
      />

      <section className="vs-card" aria-labelledby="cross-risk-heading">
        <h2 id="cross-risk-heading" className="vs-card__title">
          {mode === "advanced" ? "Final Trade Decision & Risk" : "Trade Decision & Risk"}
        </h2>
        <div className="vs-setup">
          <span className="vs-setup__group">
            <span className="vs-setup__label">Final Trade Decision</span>
            <span className="vs-badge" data-direction={analysis.direction} data-testid="cross-final-direction">
              {analysis.direction}
            </span>
          </span>
          <span className="vs-setup__group">
            <span className="vs-setup__label">Final Signal Strength</span>
            <span className="vs-setup__value" data-testid="cross-signal-strength">
              {analysis.signal_strength} / 100
            </span>
          </span>
        </div>
        <p className="vs-disclosure" data-testid="cross-strength-disclosure">
          Risk-qualified rule-confluence score, not a probability or win rate.
        </p>
        {/*
          Why the final decision is what it is, in one sentence. The
          v3 surface states the same thing in the same place, so the two
          pages read alike for equivalent evidence.
        */}
        <p className="vs-disclosure" data-testid="cross-decision-reason">
          Decision reason:{" "}
          {actionable
            ? `Technical ${technicalDirection} met the score threshold and risk levels are valid.`
            : decisionExplanation}
        </p>
        {actionable ? (
          <div className="vs-metrics" data-testid="cross-risk-levels">
            <Metric label="Entry" role="entry" value={price(analysis, analysis.entry)} />
            <Metric label="Stop Loss (SL)" role="stop" value={price(analysis, analysis.stop_loss)} />
            <Metric label="Take Profit (TP)" role="target" value={price(analysis, analysis.take_profit)} />
          </div>
        ) : (
          <>
            <Notice tone="warning">No trade setup is available.</Notice>
            <div className="vs-metrics" data-testid="cross-risk-levels-unavailable">
              <Metric label="Entry" value="—" />
              <Metric label="Stop Loss (SL)" value="—" />
              <Metric label="Take Profit (TP)" value="—" />
            </div>
          </>
        )}
        <p className="vs-disclosure">Reference analysis only; not an executable order.</p>
      </section>

      <WhySignal
        headingId="cross-evidence-heading"
        testId="cross-why-signal"
        outcome={analysis.direction}
        items={evidenceItems}
        emptyNote="No scored indicators are available for this result."
      />

      {/*
        No News card at all for cross-asset markets. This surface has no
        news integration, so even a card saying "not available" invites
        the reader to believe a check was attempted. Nothing was checked,
        so nothing is claimed.
      */}

      {/*
        Secondary deterministic detail: below the decision and the
        plain-language evidence, and deliberately above the AI Explanation
        (`PRODUCT_UX_CONTENT_GUIDE.md` §5.3).
      */}
      <section className="vs-card" aria-labelledby="cross-market-heading">
        <h2 id="cross-market-heading" className="vs-card__title">Market Overview</h2>
        <div className="vs-grid">
          <Stat label="Instrument" value={analysis.instrument} />
          <Stat label="Asset Class" value={analysis.asset_class} />
          <Stat label="Data Interval" value={dataLabel} />
          <Stat label="Data Provider" value={crossAssetProviderLabel(analysis.provider)} />
          {analysis.source_symbol && (
            <Stat label="Broker Symbol" value={analysis.source_symbol} />
          )}
          {analysis.quote_basis && (
            <Stat label="Chart Price Basis" value={analysis.quote_basis} />
          )}
          <Stat label="Trading Style" value={TRADING_STYLE_LABEL[analysis.style]} />
          <Stat label="Market State" value={analysis.market_state} />
        </div>
        {analysis.strategy_requested !== "AUTO" && (
          <Notice tone="warning">
            Alternative strategy result:{" "}
            {STRATEGY_FAMILY_LABEL[analysis.strategy_used]}. Compare only with
            the same strategy and observation date.
          </Notice>
        )}
      </section>

      {mode === "advanced" ? (
        <section className="vs-card" aria-labelledby="cross-strategy-heading">
          <h2 id="cross-strategy-heading" className="vs-card__title">Strategy</h2>
          <div className="vs-defs">
            <DefinitionRow label="Requested Strategy" value={STRATEGY_FAMILY_LABEL[analysis.strategy_requested]} />
            <DefinitionRow label="Selected Strategy" value={STRATEGY_FAMILY_LABEL[analysis.strategy_used]} />
          </div>
        </section>
      ) : (
        <section className="vs-card" aria-labelledby="cross-technical-heading">
          <h2 id="cross-technical-heading" className="vs-card__title">Technical Analysis</h2>
          <div className="vs-defs">
            <DefinitionRow label="Requested Strategy" value={STRATEGY_FAMILY_LABEL[analysis.strategy_requested]} />
            <DefinitionRow label="Selected Strategy" value={STRATEGY_FAMILY_LABEL[analysis.strategy_used]} />
          </div>
          <TechnicalSignal score={score} direction={technicalDirection} bias={marketBias} referenceOnly={referenceOnly} />
        </section>
      )}

      {mode === "advanced" && (
        <section className="vs-card" aria-labelledby="cross-signal-heading">
          <h2 id="cross-signal-heading" className="vs-card__title">Technical Signal</h2>
          <TechnicalSignal score={score} direction={technicalDirection} bias={marketBias} referenceOnly={referenceOnly} />
        </section>
      )}

      <section className="vs-card" aria-labelledby="cross-explanation-heading">
        <span className="vs-ai-tag">AI · Non-authoritative</span>
        <h2 id="cross-explanation-heading" className="vs-card__title" style={{ marginTop: 8 }}>AI Explanation</h2>
        {explanationState === "loading" ? (
          <div aria-live="polite" aria-busy="true">
            <p style={{ marginTop: 0 }}>Generating AI Explanation...</p>
            <Skeleton height={14} width="90%" />
            <div style={{ height: 8 }} />
            <Skeleton height={14} width="70%" />
          </div>
        ) : (
          <>
        {(analysis.explanation.status === "DETERMINISTIC_FALLBACK" || explanationState === "error") && (
          <Notice>
            The AI-generated explanation was not accepted. This summary comes directly from the deterministic analysis.
          </Notice>
        )}
        <StructuredExplanationSectionsView sections={explanationSections} />
        {explanationState === "error" && onRetryExplanation && (
          <Button
            type="button"
            variant="secondary"
            onClick={onRetryExplanation}
            style={{ marginTop: "var(--s4)" }}
          >
            Try Again
          </Button>
        )}
          </>
        )}
      </section>

      <section className="vs-card" aria-labelledby="cross-details-heading">
        <h2 id="cross-details-heading" className="vs-card__title">
          {mode === "advanced" ? "Analysis Details" : "Data & Analysis Details"}
        </h2>
        <div className="vs-defs">
          <DefinitionRow label="Generated At" value={formatUtcTimestamp(analysis.generated_at)} />
          <DefinitionRow label="Feature Version" value={analysis.feature_version} />
          <DefinitionRow label="Risk Version" value={analysis.risk_version} />
        </div>
        <p className="vs-disclosure">
          {analysis.data_shape === "DAILY_REFERENCE"
            ? "Analysis uses a daily reference-price series within the verified capability."
            : "Analysis uses closed price bars at the verified interval; volume is not used."}
        </p>
      </section>
    </div>
  );
}
