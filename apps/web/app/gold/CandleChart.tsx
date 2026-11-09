"use client";

import type { Candle } from "./types";

const WIDTH = 720;
const HEIGHT = 260;
const PAD = 8;

/**
 * A plain inline SVG candle series. No charting dependency: the page needs
 * one read-only M15 series, and a library would be a bigger surface than the
 * thirty lines of arithmetic below.
 */
export function CandleChart({ candles, label }: { candles: Candle[]; label: string }) {
  if (candles.length === 0) {
    return <p className="rounded-md border border-dashed border-border px-3 py-10 text-center
      text-sm text-muted-foreground">
      No candle series is available. A read-only account export carries account numbers, not a
      price history, and no account is a source of one until it is connected — so nothing is
      drawn rather than drawing an invented series.
    </p>;
  }
  const highs = candles.map((candle) => Number(candle.high));
  const lows = candles.map((candle) => Number(candle.low));
  const top = Math.max(...highs);
  const bottom = Math.min(...lows);
  const span = top - bottom || 1;
  const slot = (WIDTH - PAD * 2) / candles.length;
  const y = (price: number) => PAD + ((top - price) / span) * (HEIGHT - PAD * 2);
  const last = candles[candles.length - 1];

  return <figure className="m-0">
    <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-56 w-full sm:h-64" role="img"
      aria-label={`${label}. ${candles.length} candles from ${candles[0].open_utc} to ${last.open_utc}, low ${bottom.toFixed(2)}, high ${top.toFixed(2)}, last close ${last.close}.`}>
      <line x1={PAD} x2={WIDTH - PAD} y1={y(Number(last.close))} y2={y(Number(last.close))}
        stroke="currentColor" strokeDasharray="4 4" className="text-muted-foreground" />
      {candles.map((candle, index) => {
        const open = Number(candle.open);
        const close = Number(candle.close);
        const up = close >= open;
        const x = PAD + slot * index + slot / 2;
        const bodyTop = y(Math.max(open, close));
        const bodyHeight = Math.max(1, Math.abs(y(open) - y(close)));
        return <g key={candle.open_utc} className={up ? "text-positive" : "text-negative"}>
          <line x1={x} x2={x} y1={y(Number(candle.high))} y2={y(Number(candle.low))}
            stroke="currentColor" strokeWidth={1} />
          <rect x={x - Math.max(1, slot * 0.3)} y={bodyTop} width={Math.max(2, slot * 0.6)}
            height={bodyHeight} fill="currentColor" />
        </g>;
      })}
    </svg>
    <figcaption className="mt-1 text-xs text-muted-foreground">
      {label} · {candles.length} M15 candles · last close {last.close} · range {bottom.toFixed(2)}–{top.toFixed(2)}
    </figcaption>
  </figure>;
}
