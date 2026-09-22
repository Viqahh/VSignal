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

/** Factual state display only -- never "Strong Buy"/"Strong Sell"/a
 * bullish-bearish or recommendation claim. `null` (kept for component
 * safety; the hardened contract already prevents it on an AVAILABLE
 * item) renders as "—", distinct from the explicit true/false states. */
function booleanStateCopy(value: boolean | null | undefined): string {
  if (value === true) return "Terdeteksi";
  if (value === false) return "Tidak terdeteksi";
  return "—";
}

/**
 * One canonical market as a scanner record row. Every market is rendered
 * regardless of `status`/`qualifies` -- the scanner never hides a market
 * or silently cherry-picks directional outcomes (§16). Rendered in the
 * exact server-supplied canonical order; this component never sorts or
 * ranks.
 *
 * D141: a record row rather than a card, so markets can be compared down a
 * column on desktop; the same markup recomposes into a stacked record on
 * narrow viewports via `data-label`.
 */
export function ScannerMarketRow({ item }: { item: ScannerItem }) {
  if (item.status === "UNAVAILABLE") {
    return (
      <tr data-testid={`scanner-row-${item.symbol}`}>
        <th scope="row" className="vs-records__symbol" data-label="Pasar">
          {item.symbol}
        </th>
        <td data-label="Status" colSpan={9}>
          {scannerUnavailableReasonCopy(item.unavailable_reason)}
        </td>
      </tr>
    );
  }

  const notes =
    item.matched_conditions.length === 0
      ? ["Tidak ada kondisi scanner v0.1 yang terdeteksi pada snapshot ini."]
      : item.matched_conditions.map((code) => scannerConditionCopy(code));
  const allNotes = [
    ...notes,
    ...item.quality_notes.map((code) => qualityNoteCopy(code)),
  ];

  return (
    <>
      <tr data-testid={`scanner-row-${item.symbol}`}>
        <th scope="row" className="vs-records__symbol" data-label="Pasar">
          {item.symbol} <span className="vs-records__tf">{item.timeframe}</span>
        </th>
        <td data-label="Technical Bias">
          {item.technical_bias ? (
            <span className="vs-badge" data-direction={item.technical_bias}>
              {DIRECTION_LABEL[item.technical_bias]}
            </span>
          ) : (
            "—"
          )}
        </td>
        <td data-label="Signal Strength">
          {formatSignalStrength(item.signal_strength)}
        </td>
        <td data-label="Score">{numOrDash(item.technical_score)}</td>
        <td data-label="RSI14">{numOrDash(item.rsi14)}</td>
        <td data-label="ADX14">{numOrDash(item.adx14)}</td>
        <td data-label="Breakout 20-bar">
          {booleanStateCopy(item.breakout_high20)}
        </td>
        <td data-label="Breakdown 20-bar">
          {booleanStateCopy(item.breakdown_low20)}
        </td>
        <td data-label="Harga penutupan">
          {item.latest_closed_candle_close ?? "—"}
        </td>
        <td data-label="Data pasar per">
          {formatUtcTimestamp(item.market_data_as_of)}
        </td>
      </tr>
      <tr className="vs-records__notes">
        <td data-label="" colSpan={10}>
          <ul>
            {allNotes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </td>
      </tr>
    </>
  );
}
