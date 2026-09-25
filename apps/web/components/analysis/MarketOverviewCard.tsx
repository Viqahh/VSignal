import type { MarketOverview } from "../../lib/contracts/analysis";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import {
  TIMEFRAME_STYLE_LABEL,
  type Timeframe,
} from "../../lib/product/constants";
import { DefinitionRow, Stat } from "../ui/Stat";

function styleLabelFor(timeframe: string): string {
  return TIMEFRAME_STYLE_LABEL[timeframe as Timeframe] ?? "—";
}

/**
 * Accepted v1 market overview.
 *
 * D143: the same three-tier shape the rest of the product uses — primary
 * market context, then compact secondary candle data, then quiet
 * provenance. Every contract field the card carried before is still
 * rendered; only their relative weight changed.
 */
export function MarketOverviewCard({
  overview,
  summaryOnly = false,
}: {
  overview: MarketOverview;
  summaryOnly?: boolean;
}) {
  const candle = overview.latest_closed_candle;

  return (
    <section className="vs-card" aria-labelledby="market-overview-heading">
      <h2 id="market-overview-heading" className="vs-card__title">
        Market Overview
      </h2>

      <div className="vs-grid">
        <Stat label="Symbol" value={overview.symbol} />
        <Stat label="Timeframe" value={overview.timeframe} />
        <Stat label="Trading Style" value={styleLabelFor(overview.timeframe)} />
        <Stat
          label="Latest Close"
          value={formatDecimalOrDash(candle.close)}
        />
      </div>

      {!summaryOnly && <div className="vs-defs" style={{ marginTop: "var(--s3)" }}>
        <DefinitionRow label="Open" value={formatDecimalOrDash(candle.open)} />
        <DefinitionRow label="High" value={formatDecimalOrDash(candle.high)} />
        <DefinitionRow label="Low" value={formatDecimalOrDash(candle.low)} />
        <DefinitionRow
          label="Volume"
          value={formatDecimalOrDash(candle.volume)}
        />
        <DefinitionRow label="Trade Count" value={candle.trade_count} />
      </div>}

      {!summaryOnly && <div className="vs-meta">
        <span className="vs-meta__item">
          Candle Open: <b>{formatUtcTimestamp(candle.open_time)}</b>
        </span>
        <span className="vs-meta__item">
          Candle Close: <b>{formatUtcTimestamp(candle.close_time)}</b>
        </span>
        <span className="vs-meta__item">
          Market Data As Of:{" "}
          <b>{formatUtcTimestamp(overview.market_data_as_of)}</b>
        </span>
        <span className="vs-meta__item">
          Data Provider: <b>{overview.market_data_provider}</b>
        </span>
      </div>}
    </section>
  );
}
