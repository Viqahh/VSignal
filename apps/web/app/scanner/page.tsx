"use client";

import { useMemo, useState } from "react";
import { ScanSearch } from "lucide-react";
import { Select } from "../../components/ui/Select";
import { TimeframeSelect } from "../../components/ui/TimeframeSelect";
import { Button } from "../../components/ui/Button";
import { Stat } from "../../components/ui/Stat";
import { ScannerMarketRow } from "../../components/scanner/ScannerMarketRow";
import { PageHeader } from "../../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../../components/ui/StateCard";
import { useScannerWorkflow } from "../../components/scanner/useScannerWorkflow";
import { SCANNER_DISCLOSURE } from "../../lib/product/disclosures";
import { scannerErrorCopy } from "../../lib/product/copy";
import {
  SCANNER_TIMEFRAMES,
  isScannerTimeframe,
  type ScannerItem,
} from "../../lib/contracts/scanner";

type DisplayFilter =
  "ALL" | "QUALIFYING" | "BUY" | "SELL" | "NO_TRADE" | "UNAVAILABLE";

const DISPLAY_FILTER_OPTIONS: Array<{ value: DisplayFilter; label: string }> = [
  { value: "ALL", label: "All" },
  { value: "QUALIFYING", label: "Meets Conditions" },
  { value: "BUY", label: "BUY" },
  { value: "SELL", label: "SELL" },
  { value: "NO_TRADE", label: "NO_TRADE" },
  { value: "UNAVAILABLE", label: "Unavailable" },
];

function matchesDisplayFilter(
  item: ScannerItem,
  filter: DisplayFilter,
): boolean {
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
  const { timeframe, setTimeframe, status, result, errorCode, runScan } =
    useScannerWorkflow();
  // Purely client-side display filter -- never triggers another backend
  // scan and is never persisted (§47).
  const [displayFilter, setDisplayFilter] = useState<DisplayFilter>("ALL");

  const visibleItems = useMemo(() => {
    if (!result) return [];
    return result.items.filter((item) =>
      matchesDisplayFilter(item, displayFilter),
    );
  }, [result, displayFilter]);

  const isLoading = status === "loading";

  return (
    <div className="vs-stack">
      <PageHeader
        title="Market Scanner"
        lead="Scan deterministic technical conditions across all supported markets."
      />

      <section className="rounded-xl border border-border bg-card p-5 shadow-sm shadow-black/20">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <TimeframeSelect
            id="scanner-timeframe"
            value={timeframe}
            onChange={(value) => {
              if (isScannerTimeframe(value)) setTimeframe(value);
            }}
            options={SCANNER_TIMEFRAMES.map((value) => ({
              value,
              label: value,
            }))}
          />
          <Button
            type="button"
            onClick={() => void runScan()}
            disabled={isLoading}
            aria-busy={isLoading}
            className="h-11 w-full lg:w-auto"
          >
            <ScanSearch size={16} aria-hidden="true" />
            {isLoading
              ? "Scanning markets..."
              : result
                ? "Scan Again"
                : "Run Scanner"}
          </Button>
        </div>
      </section>

      <div aria-live="polite" aria-busy={isLoading}>
        {status === "idle" && result === null && (
          <StateCard
            title="Scanner has not run yet"
            body="Select a timeframe, then run the scanner across all supported markets."
          />
        )}

        {status === "loading" && result === null && <LoadingCard />}

        {status === "error" && (
          <StateCard
            tone="danger"
            title="Scanner could not run"
            body={scannerErrorCopy(errorCode ?? undefined)}
            actions={
              <Button
                type="button"
                variant="secondary"
                onClick={() => void runScan()}
              >
                Try Again
              </Button>
            }
          />
        )}

        {result && (
          <>
            <section className="vs-card">
              <div className="vs-grid">
                <Stat
                  label="Scanned"
                  value={`${result.total_markets} markets`}
                />
                <Stat label="Available Data" value={result.available_markets} />
                <Stat
                  label="Meets Conditions"
                  value={result.qualifying_markets}
                />
                <Stat
                  label="Unavailable Data"
                  value={result.unavailable_markets}
                />
              </div>
              <div className="vs-disclosure">{SCANNER_DISCLOSURE}</div>
            </section>

            <div className="vs-history-filters">
              <Select
                id="scanner-display-filter"
                label="Show"
                value={displayFilter}
                onChange={(event) =>
                  setDisplayFilter(event.target.value as DisplayFilter)
                }
                options={DISPLAY_FILTER_OPTIONS}
              />
            </div>

            {visibleItems.length === 0 ? (
              <StateCard
                title="No markets match this filter"
                body="Change the display filter to see other markets. Filtering does not run a new scan."
              />
            ) : (
              <section className="vs-card">
                {result.unavailable_markets > 0 && (
                  <div className="vs-disclosure" role="status">
                    Some markets were unavailable during this scan. Available results remain visible without fabricated replacements.
                  </div>
                )}
                <div className="vs-records-scroll">
                  <table className="vs-records">
                    <caption className="vs-sr-only">
                      Scanner results by market in the server-defined canonical order.
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">Market</th>
                        <th scope="col">Asset Class</th>
                        <th scope="col">Timeframe</th>
                        <th scope="col">Technical Direction</th>
                        <th scope="col">Final Decision</th>
                        <th scope="col">Signal Strength</th>
                        <th scope="col">Score</th>
                        <th scope="col">RSI14</th>
                        <th scope="col">ADX14</th>
                        <th scope="col">Breakout 20-bar</th>
                        <th scope="col">Breakdown 20-bar</th>
                        <th scope="col">Provider</th>
                        <th scope="col">Latest Observation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleItems.map((item) => (
                        <ScannerMarketRow key={item.symbol} item={item} />
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </>
        )}
      </div>
    </div>
  );
}
