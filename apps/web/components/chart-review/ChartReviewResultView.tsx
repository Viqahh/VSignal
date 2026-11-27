/**
 * Chart Review result surface.
 *
 * A2C re-hierarchized this view. v0.1 led with a full authoritative
 * data table, then a flat list of extracted strings; the reader had to
 * assemble the reading themselves, and the one thing they most wanted --
 * what the chart appears to be doing -- was a single free-text field
 * halfway down.
 *
 * The accepted order is now:
 *
 *   1. Visual Analysis Summary    5. Bullish / Bearish Scenarios
 *   2. Market Structure           6. Verified Reconciliation
 *   3. Support & Resistance       7. Advanced Evidence & Limitations
 *   4. Visible Indicators
 *
 * Two deliberate properties:
 *
 * - **Interpretation renders even when verification does not.** A chart
 *   whose UTC time cannot be read still produces a usable reading, so
 *   sections 1-5 stand on their own and section 6 fails closed with
 *   `Not Verified` rather than suppressing them. What never happens is
 *   interpretation being presented as verified.
 * - **Authoritative data is no longer the lead.** It moved into section
 *   7 beside the provenance it belongs with, except for Technical Bias,
 *   which stays at the top of section 1 -- it is the only decision
 *   source on this page, so it must be visible before any
 *   interpretation, not after it.
 */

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
import {
  hasInterpretation,
  hasLevels,
  IndicatorsSection,
  LevelZonesSection,
  MarketStructureSection,
  ScenariosSection,
} from "./ChartInterpretation";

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
  const reading = result.ai_chart_reading?.reading ?? null;

  return (
    <div className="vs-stack">
      {/* 1. Visual Analysis Summary */}
      <VisualAnalysisSummary result={result} historical={historical} />

      {/* 2-5. Structured interpretation. Each section is omitted when the
          provider returned nothing for it -- see ChartInterpretation. */}
      {reading?.readable && reading.market_structure != null && (
        <MarketStructureSection structure={reading.market_structure.value} />
      )}
      {reading?.readable && hasLevels(reading) && (
        <LevelZonesSection
          zones={reading.level_zones.map((zone) => zone.value)}
          supports={reading.support_candidates.map((level) => level.value)}
          resistances={reading.resistance_candidates.map((level) => level.value)}
        />
      )}
      {reading?.readable && reading.indicator_readings.length > 0 && (
        <IndicatorsSection
          indicators={reading.indicator_readings.map((indicator) => indicator.value)}
        />
      )}
      {reading?.readable && reading.conditional_scenarios.length > 0 && (
        <ScenariosSection
          scenarios={reading.conditional_scenarios.map((scenario) => scenario.value)}
        />
      )}

      {/* 6. Verified Reconciliation */}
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

      {/* 7. Advanced Evidence & Limitations */}
      <AdvancedEvidence result={result} historical={historical} />

      <div className="vs-disclosure">{CHART_REVIEW_DISCLOSURE}</div>
    </div>
  );
}

/** 1. Visual Analysis Summary */
function VisualAnalysisSummary({
  result,
  historical,
}: {
  result: ChartReviewResult;
  historical: boolean;
}) {
  const snapshot = result.authoritative_market_snapshot;
  const reading = result.ai_chart_reading?.reading ?? null;

  return (
    <section className="vs-card" aria-labelledby="chart-summary-heading">
      {historical && <span className="vs-history-detail-label">Historical Snapshot</span>}
      <h2 id="chart-summary-heading" className="vs-card__title">
        Visual Analysis Summary
      </h2>

      <div className="vs-grid">
        <div className="vs-stat">
          <span className="vs-stat__label">Technical Bias (Decides)</span>
          <span className="vs-stat__value">{snapshot.technical_bias}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Selected Market</span>
          <span className="vs-stat__value">
            {snapshot.symbol} · {snapshot.timeframe}
          </span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Latest Close</span>
          <span className="vs-stat__value">{formatDecimalOrDash(snapshot.latest_close)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Chart Symbol Read</span>
          <span className="vs-stat__value">{reading?.visible_symbol?.value ?? "—"}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Chart Timeframe Read</span>
          <span className="vs-stat__value">{reading?.visible_timeframe?.value ?? "—"}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Chart Price Read</span>
          <span className="vs-stat__value">
            {formatDecimalOrDash(reading?.visible_current_price?.value ?? null)}
          </span>
        </div>
      </div>

      {reading != null && (
        <>
          <span className="vs-ai-tag" style={{ display: "inline-block", marginTop: 12 }}>
            From Image · Non-Authoritative
          </span>
          {reading.readable ? (
            <>
              <p style={{ color: "var(--muted)", fontSize: 13, margin: "8px 0 0" }}>
                Everything below is what the AI says it saw, in its own words. Victory AI checks that
                it gave a reason, not that the reason is correct — only the Verified Reconciliation
                section compares anything against market data.
              </p>
              {reading.trend_structure != null && (
                <p className="vs-ai-section__body" style={{ marginTop: 8 }}>
                  {reading.trend_structure.value}
                </p>
              )}
              {!hasInterpretation(reading) && !hasLevels(reading) && (
                <p style={{ color: "var(--muted)", fontSize: 13, marginTop: 8 }}>
                  The AI returned no structured interpretation for this screenshot. Nothing is
                  inferred in its place.
                </p>
              )}
            </>
          ) : (
            <p style={{ color: "var(--muted)", fontSize: 14, marginTop: 8 }}>
              AI could not read this chart.
            </p>
          )}
        </>
      )}
    </section>
  );
}

/** 6. Verified Reconciliation */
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
        {" — "}
        {status.detail}
      </div>
      {result.classification && (
        <p style={{ color: "var(--muted)", fontSize: 13, margin: "0 0 12px" }}>
          {RECONCILIATION_COPY[result.classification]}
        </p>
      )}
      {!status.verified && (
        <p style={{ color: "var(--muted)", fontSize: 13, margin: "0 0 12px" }}>
          The visual sections above still stand on their own, but they are not verified against
          market data. Treat them as a reading of your screenshot only.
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

/** 7. Advanced Evidence & Limitations -- collapsed by default. */
function AdvancedEvidence({
  result,
  historical,
}: {
  result: ChartReviewResult;
  historical: boolean;
}) {
  const snapshot = result.authoritative_market_snapshot;
  const reading = result.ai_chart_reading?.reading ?? null;
  const ai = result.ai_chart_reading;

  return (
    <section className="vs-card">
      <details className="vs-advanced" style={{ marginTop: 0, borderTop: "none", paddingTop: 0 }}>
        <summary className="vs-advanced__summary">Advanced Evidence &amp; Limitations</summary>

        <dl className="vs-defs" style={{ marginTop: 12 }}>
          <div className="vs-def">
            <dt className="vs-def__label">Market Data Source</dt>
            <dd className="vs-def__value">{snapshot.market_data_provider}</dd>
          </div>
          <div className="vs-def">
            <dt className="vs-def__label">Data Updated</dt>
            <dd className="vs-def__value">{formatUtcTimestamp(snapshot.market_data_as_of)}</dd>
          </div>
          <div className="vs-def">
            <dt className="vs-def__label">Latest Candle Opened</dt>
            <dd className="vs-def__value">
              {formatUtcTimestamp(snapshot.latest_closed_candle_open_time)}
            </dd>
          </div>
          <div className="vs-def">
            <dt className="vs-def__label">Chart Time Read (UTC)</dt>
            <dd className="vs-def__value">
              {formatUtcTimestamp(reading?.visible_timestamp?.value ?? null)}
            </dd>
          </div>
          <div className="vs-def">
            <dt className="vs-def__label">Strategy Version</dt>
            <dd className="vs-def__value">{snapshot.strategy_version}</dd>
          </div>
          <div className="vs-def">
            <dt className="vs-def__label">Contract Version</dt>
            <dd className="vs-def__value">{result.provenance.contract_version}</dd>
          </div>
          <div className="vs-def">
            <dt className="vs-def__label">Reading Schema</dt>
            <dd className="vs-def__value">{result.provenance.schema_version}</dd>
          </div>
          <div className="vs-def">
            <dt className="vs-def__label">Reconciliation Rules</dt>
            <dd className="vs-def__value">{result.provenance.reconciliation_version}</dd>
          </div>
          {ai && (
            <div className="vs-def">
              <dt className="vs-def__label">Read By</dt>
              <dd className="vs-def__value">
                {ai.provider} ({ai.model})
              </dd>
            </div>
          )}
          {historical && ai && (
            <div className="vs-def">
              <dt className="vs-def__label">Image Digest (Audit)</dt>
              <dd className="vs-def__value">{ai.image_digest}</dd>
            </div>
          )}
        </dl>

        {reading != null && reading.visible_price_levels.length > 0 && (
          <div className="vs-ai-section" style={{ marginTop: 16 }}>
            <h3 className="vs-ai-section__title">Other Visible Price Levels</h3>
            <p className="vs-ai-section__body">
              {reading.visible_price_levels
                .map((level) => formatDecimalOrDash(level.value))
                .join(", ")}
            </p>
          </div>
        )}

        {reading != null && reading.visible_indicators.length > 0 && (
          <div className="vs-ai-section">
            <h3 className="vs-ai-section__title">Indicator Labels Read</h3>
            <p className="vs-ai-section__body">
              {reading.visible_indicators.map((indicator) => indicator.value).join(", ")}
            </p>
          </div>
        )}

        {reading != null && reading.annotations.length > 0 && (
          <div className="vs-ai-section">
            <h3 className="vs-ai-section__title">Annotations On The Chart</h3>
            <p className="vs-ai-section__body">
              {reading.annotations.map((annotation) => annotation.value).join(", ")}
            </p>
          </div>
        )}

        {reading != null && reading.limitations.length > 0 && (
          <div className="vs-ai-section">
            <h3 className="vs-ai-section__title">Reading Limitations</h3>
            <ul className="vs-ai-evidence">
              {reading.limitations.map((limitation) => (
                <li key={limitation}>{limitation}</li>
              ))}
            </ul>
          </div>
        )}

        <p style={{ color: "var(--muted)", fontSize: 13, marginTop: 16 }}>
          A chart time is reported only when the AI could read it as UTC; Victory AI cannot
          independently confirm a chart&apos;s timezone and never guesses one. Your screenshot is
          not retained.
        </p>
      </details>
    </section>
  );
}
