import type { ScannerItem } from "../../lib/contracts/scanner";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { formatSignalStrength } from "../../lib/format/percent";
import {
  DIRECTION_LABEL,
  qualityNoteCopy,
  scannerConditionCopy,
  scannerUnavailableReasonCopy,
} from "../../lib/product/copy";

function numOrDash(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : String(value);
}

/**
 * One canonical market's scanner card. Every card is rendered
 * regardless of `status`/`qualifies` -- the scanner never hides a
 * market or silently cherry-picks directional outcomes (§16). Rendered
 * in the exact server-supplied canonical order; this component itself
 * never sorts/ranks.
 */
export function ScannerMarketCard({ item }: { item: ScannerItem }) {
  if (item.status === "UNAVAILABLE") {
    return (
      <section className="vs-card" aria-label={`${item.symbol} — data tidak tersedia`}>
        <div className="vs-card__title">{item.symbol}</div>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          {scannerUnavailableReasonCopy(item.unavailable_reason)}
        </p>
      </section>
    );
  }

  return (
    <section className="vs-card" aria-label={`${item.symbol} — ${item.timeframe}`}>
      <div className="vs-card__title">
        {item.symbol} · {item.timeframe}
      </div>

      <div className="vs-grid" style={{ marginBottom: 12 }}>
        <div className="vs-stat">
          <span className="vs-stat__label">Harga Penutupan Terakhir</span>
          <span className="vs-stat__value">{item.latest_closed_candle_close ?? "—"}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Data Pasar Per</span>
          <span className="vs-stat__value">{formatUtcTimestamp(item.market_data_as_of)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Technical Bias</span>
          {item.technical_bias ? (
            <span className="vs-badge" data-direction={item.technical_bias}>
              {DIRECTION_LABEL[item.technical_bias]}
            </span>
          ) : (
            <span className="vs-stat__value">—</span>
          )}
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Technical Score</span>
          <span className="vs-stat__value">{numOrDash(item.technical_score)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Signal Strength</span>
          <span className="vs-stat__value">{formatSignalStrength(item.signal_strength)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">RSI14</span>
          <span className="vs-stat__value">{numOrDash(item.rsi14)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">ADX14</span>
          <span className="vs-stat__value">{numOrDash(item.adx14)}</span>
        </div>
      </div>

      <h3 style={{ fontSize: 14, margin: "12px 0 8px" }}>Kondisi Scanner</h3>
      {item.matched_conditions.length === 0 ? (
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          Tidak ada kondisi scanner v0.1 yang terdeteksi pada snapshot ini.
        </p>
      ) : (
        <ul className="vs-list">
          {item.matched_conditions.map((condition) => (
            <li key={condition} className="vs-notice">
              {scannerConditionCopy(condition)}
            </li>
          ))}
        </ul>
      )}

      {item.quality_notes.length > 0 && (
        <>
          <h3 style={{ fontSize: 14, margin: "12px 0 8px" }}>Catatan Kualitas</h3>
          <ul className="vs-list">
            {item.quality_notes.map((code) => (
              <li key={code} className="vs-notice">
                {qualityNoteCopy(code)}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
