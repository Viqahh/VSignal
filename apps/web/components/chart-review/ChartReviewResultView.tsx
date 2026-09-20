import type { ChartReviewResult } from "../../lib/contracts/chartReview";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { CHART_STATUS_COPY, RECONCILIATION_COPY } from "../../lib/product/copy";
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
   * the surface "Snapshot Historis" and never offers a retry action
   * (there is nothing to re-run; the stored result is replayed as-is). */
  historical?: boolean;
}) {
  const snapshot = result.authoritative_market_snapshot;

  return (
    <div>
      <section className="vs-card" aria-labelledby="chart-authoritative-heading">
        {historical && <span className="vs-history-detail-label">Snapshot Historis</span>}
        <h2 id="chart-authoritative-heading" className="vs-card__title">
          Data Pasar Backend (Otoritatif)
        </h2>
        <div className="vs-grid">
          <div className="vs-stat">
            <span className="vs-stat__label">Simbol</span>
            <span className="vs-stat__value">{snapshot.symbol}</span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Timeframe</span>
            <span className="vs-stat__value">{snapshot.timeframe}</span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Harga Penutupan Terakhir</span>
            <span className="vs-stat__value">{formatDecimalOrDash(snapshot.latest_close)}</span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Technical Bias</span>
            <span className="vs-stat__value">{snapshot.technical_bias}</span>
          </div>
          <div className="vs-stat">
            <span className="vs-stat__label">Data Diperbarui</span>
            <span className="vs-stat__value">{formatUtcTimestamp(snapshot.market_data_as_of)}</span>
          </div>
        </div>
      </section>

      {result.status === "AVAILABLE" ? (
        <section className="vs-card" aria-labelledby="chart-reconciliation-heading">
          <h2 id="chart-reconciliation-heading" className="vs-card__title">
            Hasil Pencocokan
          </h2>
          {result.classification && (
            <div className="vs-notice" role="status" style={{ marginBottom: 12 }}>
              {RECONCILIATION_COPY[result.classification]}
            </div>
          )}
          {result.warnings.length > 0 && (
            <ul className="vs-list">
              {result.warnings.map((warning, index) => (
                <li key={index} className="vs-notice vs-notice--warning">
                  {warning}
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : (
        <section className="vs-card" aria-live="polite">
          <div className="vs-notice vs-notice--warning" role="status">
            {CHART_STATUS_COPY[result.status]}
          </div>
          {onRetry && (
            <Button type="button" variant="secondary" onClick={onRetry} style={{ marginTop: 12 }}>
              Coba Lagi
            </Button>
          )}
        </section>
      )}

      {result.ai_chart_reading && (
        <section className="vs-card" aria-labelledby="chart-extraction-heading">
          <span className="vs-ai-tag">Dari gambar · non-authoritative</span>
          <h2 id="chart-extraction-heading" className="vs-card__title" style={{ marginTop: 8 }}>
            Ekstraksi AI dari Gambar
          </h2>
          <ExtractionFields reading={result.ai_chart_reading.reading} />
          {historical && (
            <p style={{ color: "var(--muted)", fontSize: 13, marginTop: 12 }}>
              Digest gambar (audit): {result.ai_chart_reading.image_digest}
            </p>
          )}
        </section>
      )}

      <div className="vs-disclosure">{CHART_REVIEW_DISCLOSURE}</div>
    </div>
  );
}

function ExtractionFields({ reading }: { reading: NonNullable<ChartReviewResult["ai_chart_reading"]>["reading"] }) {
  if (!reading.readable) {
    return <p style={{ color: "var(--muted)", fontSize: 14 }}>Chart tidak dapat dibaca oleh AI.</p>;
  }

  return (
    <div className="vs-grid">
      <div className="vs-stat">
        <span className="vs-stat__label">Simbol Terlihat</span>
        <span className="vs-stat__value">{reading.visible_symbol?.value ?? "—"}</span>
      </div>
      <div className="vs-stat">
        <span className="vs-stat__label">Timeframe Terlihat</span>
        <span className="vs-stat__value">{reading.visible_timeframe?.value ?? "—"}</span>
      </div>
      <div className="vs-stat">
        <span className="vs-stat__label">Waktu Terlihat</span>
        <span className="vs-stat__value">{formatUtcTimestamp(reading.visible_timestamp?.value ?? null)}</span>
      </div>
      <div className="vs-stat">
        <span className="vs-stat__label">Harga Terlihat</span>
        <span className="vs-stat__value">{formatDecimalOrDash(reading.visible_current_price?.value ?? null)}</span>
      </div>
      <div className="vs-stat">
        <span className="vs-stat__label">Struktur Tren</span>
        <span className="vs-stat__value">{reading.trend_structure?.value ?? "—"}</span>
      </div>
      {reading.visible_price_levels.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Level Harga Terlihat</span>
          <span className="vs-stat__value">
            {reading.visible_price_levels.map((level) => formatDecimalOrDash(level.value)).join(", ")}
          </span>
        </div>
      )}
      {reading.support_candidates.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Kandidat Support</span>
          <span className="vs-stat__value">
            {reading.support_candidates.map((level) => formatDecimalOrDash(level.value)).join(", ")}
          </span>
        </div>
      )}
      {reading.resistance_candidates.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Kandidat Resistance</span>
          <span className="vs-stat__value">
            {reading.resistance_candidates.map((level) => formatDecimalOrDash(level.value)).join(", ")}
          </span>
        </div>
      )}
      {reading.visible_indicators.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Indikator Terlihat</span>
          <span className="vs-stat__value">
            {reading.visible_indicators.map((indicator) => indicator.value).join(", ")}
          </span>
        </div>
      )}
      {reading.annotations.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Anotasi</span>
          <span className="vs-stat__value">
            {reading.annotations.map((annotation) => annotation.value).join(", ")}
          </span>
        </div>
      )}
      {reading.limitations.length > 0 && (
        <div className="vs-stat" style={{ gridColumn: "1 / -1" }}>
          <span className="vs-stat__label">Keterbatasan</span>
          <span className="vs-stat__value">{reading.limitations.join("; ")}</span>
        </div>
      )}
    </div>
  );
}
