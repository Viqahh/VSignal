import type { ChartReviewResult } from "../../lib/contracts/chartReview";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import {
  chartStatusCopy,
  chartVerificationStatus,
  chartWarningCopy,
  RECONCILIATION_COPY,
  visibleChartWarnings,
} from "../../lib/product/copy";
import { CHART_REVIEW_DISCLOSURE } from "../../lib/product/disclosures";
import { Button } from "../ui/Button";

export function ChartReviewResultView({
  result,
  onRetry,
  historical = false,
}: {
  result: ChartReviewResult;
  onRetry?: () => void;
  /** A5 (D99): when rendering a persisted historical artifact -- labels
   * the surface "Historical Snapshot" and never offers a retry action
   * (there is nothing to re-run; the stored result is replayed as-is). */
  historical?: boolean;
}) {
  const snapshot = result.authoritative_market_snapshot;

  return (
    <div>
      <section className="vs-card" aria-labelledby="chart-authoritative-heading">
        {historical && <span className="vs-history-detail-label">Historical Snapshot</span>}
        <h2 id="chart-authoritative-heading" className="vs-card__title">
          Authoritative Market Data
        </h2>
        <div className="vs-grid">
          <div className="vs-stat">
            <span className="vs-stat__label">Symbol</span>
            <span className="vs-stat__value">{snapshot.symbol}</span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Timeframe</span>
            <span className="vs-stat__value">{snapshot.timeframe}</span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Latest Close</span>
            <span className="vs-stat__value">{formatDecimalOrDash(snapshot.latest_close)}</span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Technical Bias</span>
            <span className="vs-stat__value">{snapshot.technical_bias}</span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Data Updated</span>
            <span className="vs-stat__value">{formatUtcTimestamp(snapshot.market_data_as_of)}</span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Latest Candle Opened</span>
            <span className="vs-stat__value">
              {formatUtcTimestamp(snapshot.latest_closed_candle_open_time)}
            </span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Market Data Source</span>
            <span className="vs-stat__value">{snapshot.market_data_provider}</span>
          </div>
        </div>
      </section>

      {result.ai_chart_reading && (
        <section className="vs-card" aria-labelledby="chart-visual-heading">
          <span className="vs-ai-tag">From Image · Non-Authoritative</span>
          <h2 id="chart-visual-heading" className="vs-card__title" style={{ marginTop: 8 }}>
            Visual Chart Analysis
          </h2>
          <p style={{ color: "var(--muted)", fontSize: 13, margin: "0 0 12px" }}>
            What the AI reports seeing in your screenshot. These observations stand on their own
            even when verification below is unavailable, but they never decide a trade -- the
            Technical Bias above is the only decision source.
          </p>
          <ExtractionFields reading={result.ai_chart_reading.reading} />
          <p style={{ color: "var(--muted)", fontSize: 13, marginTop: 12 }}>
            Read by {result.ai_chart_reading.provider} ({result.ai_chart_reading.model}). A chart
            time is reported only when the AI could read it as UTC; VSignal cannot independently
            confirm the chart&apos;s timezone, and never guesses one.
          </p>
          {historical && (
            <p style={{ color: "var(--muted)", fontSize: 13, marginTop: 8 }}>
              Image Digest (Audit): {result.ai_chart_reading.image_digest}
            </p>
          )}
        </section>
      )}

      {result.status === "AVAILABLE" ? (
        <VerifiedReconciliation result={result} />
      ) : (
        <section className="vs-card" aria-live="polite">
          <div className="vs-notice vs-notice--warning" role="status">
            {chartStatusCopy(result)}
          </div>
          {onRetry && (
            <Button type="button" variant="secondary" onClick={onRetry} style={{ marginTop: 12 }}>
              Try Again
            </Button>
          )}
        </section>
      )}

      <div className="vs-disclosure">{CHART_REVIEW_DISCLOSURE}</div>
    </div>
  );
}

function VerifiedReconciliation({ result }: { result: ChartReviewResult }) {
  // The reading itself decides whether a price comparison was possible:
  // a MATCH with no current price carries no warning saying so.
  const status = chartVerificationStatus(
    result.classification,
    result.warnings,
    result.ai_chart_reading?.reading.visible_current_price != null,
  );
  const warnings = visibleChartWarnings(result.classification, result.warnings);

  return (
    <section className="vs-card" aria-labelledby="chart-reconciliation-heading">
      <h2 id="chart-reconciliation-heading" className="vs-card__title">
        Verified Reconciliation
      </h2>
      <div
        className={`vs-notice${status.verified ? "" : " vs-notice--warning"}`}
        role="status"
        style={{ marginBottom: 12 }}
      >
        <strong>{status.label}</strong>
        {" \u2014 "}
        {status.detail}
      </div>
      {result.classification && (
        <p style={{ color: "var(--muted)", fontSize: 13, margin: "0 0 12px" }}>
          {RECONCILIATION_COPY[result.classification]}
        </p>
      )}
      {warnings.length > 0 && (
        <ul className="vs-list">
          {warnings.map((warning) => (
            <li key={warning} className="vs-notice vs-notice--warning">
              {chartWarningCopy(warning)}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ExtractionFields({ reading }: { reading: NonNullable<ChartReviewResult["ai_chart_reading"]>["reading"] }) {
  if (!reading.readable) {
    return <p style={{ color: "var(--muted)", fontSize: 14 }}>AI could not read this chart.</p>;
  }

  return (
    <div className="vs-grid">
      <div className="vs-stat">
        <span className="vs-stat__label">Visible Symbol</span>
        <span className="vs-stat__value">{reading.visible_symbol?.value ?? "—"}</span>
      </div>
      <div className="vs-stat">
        <span className="vs-stat__label">Visible Timeframe</span>
        <span className="vs-stat__value">{reading.visible_timeframe?.value ?? "—"}</span>
      </div>
      <div className="vs-stat">
        <span className="vs-stat__label">Visible Time</span>
        <span className="vs-stat__value">{formatUtcTimestamp(reading.visible_timestamp?.value ?? null)}</span>
      </div>
      <div className="vs-stat">
        <span className="vs-stat__label">Visible Price</span>
        <span className="vs-stat__value">{formatDecimalOrDash(reading.visible_current_price?.value ?? null)}</span>
      </div>
      <div className="vs-stat">
        <span className="vs-stat__label">Trend Structure</span>
        <span className="vs-stat__value">{reading.trend_structure?.value ?? "—"}</span>
      </div>
      {reading.visible_price_levels.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Visible Price Levels</span>
          <span className="vs-stat__value">
            {reading.visible_price_levels.map((level) => formatDecimalOrDash(level.value)).join(", ")}
          </span>
        </div>
      )}
      {reading.support_candidates.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Support Candidates</span>
          <span className="vs-stat__value">
            {reading.support_candidates.map((level) => formatDecimalOrDash(level.value)).join(", ")}
          </span>
        </div>
      )}
      {reading.resistance_candidates.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Resistance Candidates</span>
          <span className="vs-stat__value">
            {reading.resistance_candidates.map((level) => formatDecimalOrDash(level.value)).join(", ")}
          </span>
        </div>
      )}
      {reading.visible_indicators.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Visible Indicators</span>
          <span className="vs-stat__value">
            {reading.visible_indicators.map((indicator) => indicator.value).join(", ")}
          </span>
        </div>
      )}
      {reading.annotations.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Annotations</span>
          <span className="vs-stat__value">
            {reading.annotations.map((annotation) => annotation.value).join(", ")}
          </span>
        </div>
      )}
      {reading.limitations.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Limitations</span>
          <span className="vs-stat__value">{reading.limitations.join("; ")}</span>
        </div>
      )}
    </div>
  );
}
