"use client";

import Link from "next/link";
import { Select } from "../../components/ui/Select";
import { Button } from "../../components/ui/Button";
import { Skeleton } from "../../components/ui/Skeleton";
import { useHistoryListWorkflow } from "../../components/history/useHistoryListWorkflow";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import {
  SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES,
  TIMEFRAME_OPTION_LABEL,
  isSupportedSymbol,
  isSupportedTimeframe,
  type Symbol,
  type Timeframe,
} from "../../lib/product/constants";
import type { HistoryArtifactType } from "../../lib/contracts/history";

const ARTIFACT_TYPE_LABEL: Record<HistoryArtifactType, string> = {
  ANALYSIS: "Analisis",
  EXPLANATION: "Analisis + AI",
  CHART_REVIEW: "Review Chart",
};

const ARTIFACT_TYPE_OPTIONS = [
  { value: "", label: "Semua Jenis" },
  { value: "ANALYSIS", label: ARTIFACT_TYPE_LABEL.ANALYSIS },
  { value: "EXPLANATION", label: ARTIFACT_TYPE_LABEL.EXPLANATION },
  { value: "CHART_REVIEW", label: ARTIFACT_TYPE_LABEL.CHART_REVIEW },
];

export default function HistoryPage() {
  const { filters, setFilters, items, nextCursor, status, loadingMore, loadMore } =
    useHistoryListWorkflow();

  return (
    <div>
      <h1 style={{ marginBottom: 8 }}>Riwayat Analisis</h1>
      <p className="vs-history-session-notice">
        Riwayat ini tersimpan untuk browser ini dan belum terhubung ke akun. Sinkronisasi lintas
        perangkat akan tersedia setelah sistem akun ditambahkan.
      </p>

      <div className="vs-history-filters">
        <Select
          id="history-filter-symbol"
          label="Symbol"
          value={filters.symbol ?? ""}
          onChange={(event) => {
            const value = event.target.value;
            setFilters({
              ...filters,
              symbol: value && isSupportedSymbol(value) ? (value as Symbol) : null,
            });
          }}
          options={[{ value: "", label: "Semua Symbol" }, ...SUPPORTED_SYMBOLS.map((value) => ({ value, label: value }))]}
        />
        <Select
          id="history-filter-timeframe"
          label="Timeframe"
          value={filters.timeframe ?? ""}
          onChange={(event) => {
            const value = event.target.value;
            setFilters({
              ...filters,
              timeframe: value && isSupportedTimeframe(value) ? (value as Timeframe) : null,
            });
          }}
          options={[
            { value: "", label: "Semua Timeframe" },
            ...SUPPORTED_TIMEFRAMES.map((value) => ({ value, label: TIMEFRAME_OPTION_LABEL[value] })),
          ]}
        />
        <Select
          id="history-filter-type"
          label="Jenis"
          value={filters.artifactType ?? ""}
          onChange={(event) => {
            const value = event.target.value as HistoryArtifactType | "";
            setFilters({ ...filters, artifactType: value || null });
          }}
          options={ARTIFACT_TYPE_OPTIONS}
        />
      </div>

      {status === "loading" && items.length === 0 && (
        <section className="vs-card" aria-busy="true" aria-live="polite">
          <Skeleton height={18} width="40%" />
          <div style={{ height: 12 }} />
          <Skeleton height={60} />
        </section>
      )}

      {status === "error" && (
        <section className="vs-card" aria-live="polite">
          <div className="vs-notice vs-notice--danger" role="alert">
            Riwayat sedang tidak tersedia.
          </div>
        </section>
      )}

      {status === "success" && items.length === 0 && (
        <section className="vs-card">
          <p style={{ color: "var(--muted)", margin: 0 }}>Belum ada analisis yang disimpan.</p>
        </section>
      )}

      {items.length > 0 && (
        <ul className="vs-history-list">
          {items.map((item) => (
            <li key={item.id}>
              <Link href={`/history/${item.id}`} className="vs-history-card">
                <div className="vs-history-card__row">
                  <span className="vs-history-card__type">{ARTIFACT_TYPE_LABEL[item.artifact_type]}</span>
                  <span className="vs-history-card__meta">{formatUtcTimestamp(item.saved_at)}</span>
                </div>
                <div className="vs-history-card__row">
                  <span>
                    {item.symbol} · {item.timeframe}
                    {item.technical_bias ? ` · ${item.technical_bias}` : ""}
                  </span>
                  <span className="vs-history-card__meta">
                    Data pasar: {formatUtcTimestamp(item.market_data_as_of)}
                  </span>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {nextCursor && (
        <div style={{ marginTop: 16 }}>
          <Button type="button" variant="secondary" onClick={() => void loadMore()} disabled={loadingMore}>
            {loadingMore ? "Memuat..." : "Muat lebih banyak"}
          </Button>
        </div>
      )}
    </div>
  );
}
