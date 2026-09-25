"use client";

import Link from "next/link";
import { Select } from "../../components/ui/Select";
import { Button } from "../../components/ui/Button";
import { PageHeader } from "../../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../../components/ui/StateCard";
import { useHistoryListWorkflow } from "../../components/history/useHistoryListWorkflow";
import { useMarketCatalog } from "../../components/markets/useMarketCatalog";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import {
  HISTORY_TIMEFRAMES,
  isHistoryTimeframe,
  type HistoryArtifactType,
} from "../../lib/contracts/history";

const ARTIFACT_TYPE_LABEL: Record<HistoryArtifactType, string> = {
  ANALYSIS: "Analysis",
  ANALYSIS_V3: "Signal AI Analysis",
  EXPLANATION: "Analysis + AI",
  CHART_REVIEW: "Chart Review",
  CROSS_ASSET_ANALYSIS: "Cross-Asset Signal",
};

const ARTIFACT_TYPE_OPTIONS = [
  { value: "", label: "All Types" },
  { value: "ANALYSIS", label: ARTIFACT_TYPE_LABEL.ANALYSIS },
  { value: "ANALYSIS_V3", label: ARTIFACT_TYPE_LABEL.ANALYSIS_V3 },
  { value: "EXPLANATION", label: ARTIFACT_TYPE_LABEL.EXPLANATION },
  { value: "CHART_REVIEW", label: ARTIFACT_TYPE_LABEL.CHART_REVIEW },
  {
    value: "CROSS_ASSET_ANALYSIS",
    label: ARTIFACT_TYPE_LABEL.CROSS_ASSET_ANALYSIS,
  },
];

export default function HistoryPage() {
  const marketOptions = useMarketCatalog();
  const historySymbols = marketOptions.map((option) =>
    option.selection.kind === "CRYPTO"
      ? option.selection.symbol
      : option.selection.instrument,
  );
  const {
    filters,
    setFilters,
    items,
    nextCursor,
    status,
    loadingMore,
    loadMore,
  } = useHistoryListWorkflow();

  return (
    <div className="vs-stack">
      <PageHeader
        title="Analysis History"
        lead="Saved for this browser and not linked to an account. Cross-device sync will require a future account system."
      />

      <div className="vs-history-filters">
        <Select
          id="history-filter-symbol"
          label="Symbol"
          value={filters.symbol ?? ""}
          onChange={(event) => {
            const value = event.target.value;
            setFilters({
              ...filters,
              symbol: value && historySymbols.includes(value) ? value : null,
            });
          }}
          options={[
            { value: "", label: "All Symbols" },
            ...historySymbols.map((value) => ({ value, label: value })),
          ]}
        />
        <Select
          id="history-filter-timeframe"
          label="Timeframe"
          value={filters.timeframe ?? ""}
          onChange={(event) => {
            const value = event.target.value;
            setFilters({
              ...filters,
              timeframe:
                value && isHistoryTimeframe(value) ? value : null,
            });
          }}
          options={[
            { value: "", label: "All Timeframes" },
            ...HISTORY_TIMEFRAMES.map((value) => ({
              value,
              label: value === "DAILY_REFERENCE" ? "Daily Reference" : value,
            })),
          ]}
        />
        <Select
          id="history-filter-type"
          label="Type"
          value={filters.artifactType ?? ""}
          onChange={(event) => {
            const value = event.target.value as HistoryArtifactType | "";
            setFilters({ ...filters, artifactType: value || null });
          }}
          options={ARTIFACT_TYPE_OPTIONS}
        />
      </div>

      {status === "loading" && items.length === 0 && <LoadingCard />}

      {status === "error" && (
        <StateCard
          tone="danger"
          title="History could not be loaded"
          body="History is currently unavailable."
        />
      )}

      {status === "success" && items.length === 0 && (
        <StateCard
          title="No saved analysis yet"
          body="Run an analysis or Chart Review, then save the result to see it here."
        />
      )}

      {items.length > 0 && (
        <ul className="vs-history-list">
          {items.map((item) => (
            <li key={item.id}>
              <Link href={`/history/${item.id}`} className="vs-history-card">
                <div className="vs-history-card__row">
                  <span className="vs-history-card__type">
                    {ARTIFACT_TYPE_LABEL[item.artifact_type]}
                  </span>
                  <span className="vs-history-card__meta">
                    {formatUtcTimestamp(item.saved_at)}
                  </span>
                </div>
                <div className="vs-history-card__row">
                  <span>
                    {item.symbol} · {item.timeframe}
                    {item.technical_bias ? ` · ${item.technical_bias}` : ""}
                  </span>
                  <span className="vs-history-card__meta">
                    Market Data:{" "}
                    {item.data_observation ?? formatUtcTimestamp(item.market_data_as_of)}
                  </span>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {nextCursor && (
        <div>
          <Button
            type="button"
            variant="secondary"
            onClick={() => void loadMore()}
            disabled={loadingMore}
          >
            {loadingMore ? "Loading..." : "Load More"}
          </Button>
        </div>
      )}
    </div>
  );
}
