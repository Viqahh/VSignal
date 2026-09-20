"use client";

import { useMemo, useState } from "react";
import { Select } from "../../components/ui/Select";
import { Button } from "../../components/ui/Button";
import { Notice } from "../../components/ui/Notice";
import { ScannerMarketCard } from "../../components/scanner/ScannerMarketCard";
import { useScannerWorkflow } from "../../components/scanner/useScannerWorkflow";
import { SCANNER_DISCLOSURE } from "../../lib/product/disclosures";
import { scannerErrorCopy } from "../../lib/product/copy";
import {
  SUPPORTED_TIMEFRAMES,
  TIMEFRAME_OPTION_LABEL,
  isSupportedTimeframe,
  type Timeframe,
} from "../../lib/product/constants";
import type { ScannerItem } from "../../lib/contracts/scanner";

type DisplayFilter = "ALL" | "QUALIFYING" | "BUY" | "SELL" | "NO_TRADE" | "UNAVAILABLE";

const DISPLAY_FILTER_OPTIONS: Array<{ value: DisplayFilter; label: string }> = [
  { value: "ALL", label: "Semua" },
  { value: "QUALIFYING", label: "Memenuhi kondisi" },
  { value: "BUY", label: "BUY" },
  { value: "SELL", label: "SELL" },
  { value: "NO_TRADE", label: "NO_TRADE" },
  { value: "UNAVAILABLE", label: "Tidak tersedia" },
];

function matchesDisplayFilter(item: ScannerItem, filter: DisplayFilter): boolean {
  switch (filter) {
    case "ALL":
      return true;
    case "QUALIFYING":
      return item.status === "AVAILABLE" && item.qualifies;
    case "BUY":
      return item.status === "AVAILABLE" && item.technical_bias === "BUY";
    case "SELL":
      return item.status === "AVAILABLE" && item.technical_bias === "SELL";
    case "NO_TRADE":
      return item.status === "AVAILABLE" && item.technical_bias === "NO_TRADE";
    case "UNAVAILABLE":
      return item.status === "UNAVAILABLE";
  }
}

export default function ScannerPage() {
  const { timeframe, setTimeframe, status, result, errorCode, runScan } = useScannerWorkflow();
  // Purely client-side display filter -- never triggers another backend
  // scan and is never persisted (§47).
  const [displayFilter, setDisplayFilter] = useState<DisplayFilter>("ALL");

  const visibleItems = useMemo(() => {
    if (!result) return [];
    return result.items.filter((item) => matchesDisplayFilter(item, displayFilter));
  }, [result, displayFilter]);

  const isLoading = status === "loading";

  return (
    <div>
      <h1 style={{ marginBottom: 4 }}>Daily Market Scanner</h1>
      <p style={{ color: "var(--muted)", marginTop: 0, marginBottom: 16 }}>
        Scanner Pasar Harian — memindai kondisi teknikal deterministik pada pasar yang didukung
        VSignal (Daily Market Scanner / Watchlist).
      </p>

      <div className="vs-history-filters">
        <Select
          id="scanner-timeframe"
          label="Timeframe"
          value={timeframe}
          onChange={(event) => {
            const value = event.target.value;
            if (isSupportedTimeframe(value)) setTimeframe(value as Timeframe);
          }}
          options={SUPPORTED_TIMEFRAMES.map((value) => ({
            value,
            label: TIMEFRAME_OPTION_LABEL[value],
          }))}
        />
      </div>

      <div style={{ marginBottom: 16 }}>
        <Button type="button" onClick={() => void runScan()} disabled={isLoading}>
          {isLoading ? "Memindai pasar..." : result ? "Pindai Ulang" : "Jalankan Scanner"}
        </Button>
      </div>

      <div aria-live="polite" aria-busy={isLoading}>
        {status === "loading" && result === null && (
          <section className="vs-card" aria-busy="true">
            <p style={{ margin: 0 }}>Memindai pasar...</p>
          </section>
        )}

        {status === "error" && (
          <section className="vs-card">
            <Notice tone="danger">{scannerErrorCopy(errorCode ?? undefined)}</Notice>
            <div style={{ marginTop: 12 }}>
              <Button type="button" variant="secondary" onClick={() => void runScan()}>
                Coba Lagi
              </Button>
            </div>
          </section>
        )}

        {result && (
          <>
            <section className="vs-card" style={{ marginBottom: 16 }}>
              <div className="vs-grid">
                <div className="vs-stat">
                  <span className="vs-stat__label">Dipindai</span>
                  <span className="vs-stat__value">{result.total_markets} pasar</span>
                </div>
                <div className="vs-stat">
                  <span className="vs-stat__label">Data tersedia</span>
                  <span className="vs-stat__value">{result.available_markets}</span>
                </div>
                <div className="vs-stat">
                  <span className="vs-stat__label">Memenuhi kondisi</span>
                  <span className="vs-stat__value">{result.qualifying_markets}</span>
                </div>
                <div className="vs-stat">
                  <span className="vs-stat__label">Data tidak tersedia</span>
                  <span className="vs-stat__value">{result.unavailable_markets}</span>
                </div>
              </div>
              <div className="vs-disclosure">{SCANNER_DISCLOSURE}</div>
            </section>

            <div className="vs-history-filters" style={{ marginBottom: 16 }}>
              <Select
                id="scanner-display-filter"
                label="Tampilkan"
                value={displayFilter}
                onChange={(event) => setDisplayFilter(event.target.value as DisplayFilter)}
                options={DISPLAY_FILTER_OPTIONS}
              />
            </div>

            <div className="vs-grid">
              {visibleItems.map((item) => (
                <ScannerMarketCard key={item.symbol} item={item} />
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
