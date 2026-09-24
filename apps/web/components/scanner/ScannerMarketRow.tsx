import type { ScannerItem } from "../../lib/contracts/scanner";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { formatSignalStrength } from "../../lib/format/percent";
import {
  DIRECTION_LABEL,
  qualityNoteCopy,
  scannerConditionCopy,
  scannerUnavailableReasonCopy,
} from "../../lib/product/copy";

const ASSET_CLASS_LABEL = {
  CRYPTO: "Kripto",
  FOREX: "Forex",
  METAL: "Logam",
  ENERGY: "Energi",
  INDEX: "Indeks",
} as const;

function observationCopy(value: string | null): string {
  if (!value) return "—";
  return /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : formatUtcTimestamp(value);
}

function numOrDash(value: number | null): string {
  return value === null ? "—" : String(value);
}

function booleanStateCopy(value: boolean | null): string {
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
        <td data-label="Kelas aset">{ASSET_CLASS_LABEL[item.asset_class]}</td>
        <td data-label="Timeframe">{item.timeframe}</td>
        <td data-label="Status" colSpan={10}>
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
          {item.symbol}
        </th>
        <td data-label="Kelas aset">{ASSET_CLASS_LABEL[item.asset_class]}</td>
        <td data-label="Timeframe">{item.timeframe}</td>
        <td data-label="Arah teknikal">
          {item.technical_bias ? (
            <span className="vs-badge" data-direction={item.technical_bias}>
              {DIRECTION_LABEL[item.technical_bias]}
            </span>
          ) : (
            "—"
          )}
        </td>
        <td data-label="Keputusan akhir">
          {item.final_decision ? (
            <span className="vs-badge" data-direction={item.final_decision}>
              {DIRECTION_LABEL[item.final_decision]}
            </span>
          ) : "Belum dievaluasi"}
        </td>
        <td data-label="Signal Strength">
          {formatSignalStrength(item.signal_strength)}
        </td>
        <td data-label="Score">{numOrDash(item.technical_score)}</td>
        <td data-label="RSI14">{numOrDash(item.rsi14)}</td>
        <td data-label="ADX14">{numOrDash(item.adx14)}</td>
        <td data-label="Breakout 20-bar">{booleanStateCopy(item.breakout_high20)}</td>
        <td data-label="Breakdown 20-bar">{booleanStateCopy(item.breakdown_low20)}</td>
        <td data-label="Provider">{item.market_data_provider}</td>
        <td data-label="Observasi terakhir">{observationCopy(item.latest_observation)}</td>
      </tr>
      <tr className="vs-records__notes">
        <td data-label="" colSpan={13}>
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
