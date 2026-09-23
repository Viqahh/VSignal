"use client";

import Link from "next/link";
import { Select } from "../../components/ui/Select";
import { Button } from "../../components/ui/Button";
import { PageHeader } from "../../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../../components/ui/StateCard";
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
  CROSS_ASSET_ANALYSIS: "Signal Lintas Aset",
};

const ARTIFACT_TYPE_OPTIONS = [
  { value: "", label: "Semua Jenis" },
  { value: "ANALYSIS", label: ARTIFACT_TYPE_LABEL.ANALYSIS },
  { value: "EXPLANATION", label: ARTIFACT_TYPE_LABEL.EXPLANATION },
  { value: "CHART_REVIEW", label: ARTIFACT_TYPE_LABEL.CHART_REVIEW },
  {
    value: "CROSS_ASSET_ANALYSIS",
    label: ARTIFACT_TYPE_LABEL.CROSS_ASSET_ANALYSIS,
  },
];

export default function HistoryPage() {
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
        title="Riwayat Analisis"
        lead="Tersimpan untuk browser ini dan belum terhubung ke akun. Sinkronisasi lintas perangkat menyusul setelah sistem akun ditambahkan."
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
              symbol:
                value && isSupportedSymbol(value) ? (value as Symbol) : null,
            });
          }}
          options={[
            { value: "", label: "Semua Symbol" },
            ...SUPPORTED_SYMBOLS.map((value) => ({ value, label: value })),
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
                value && isSupportedTimeframe(value)
                  ? (value as Timeframe)
                  : null,
            });
          }}
          options={[
            { value: "", label: "Semua Timeframe" },
            ...SUPPORTED_TIMEFRAMES.map((value) => ({
              value,
              label: TIMEFRAME_OPTION_LABEL[value],
            })),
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

      {status === "loading" && items.length === 0 && <LoadingCard />}

      {status === "error" && (
        <StateCard
          tone="danger"
          title="Riwayat tidak dapat dimuat"
          body="Riwayat sedang tidak tersedia."
        />
      )}

      {status === "success" && items.length === 0 && (
        <StateCard
          title="Belum ada analisis yang disimpan"
          body="Jalankan analisis di halaman Analisis atau Review Chart, lalu simpan hasilnya untuk melihatnya di sini."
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
                    Data pasar:{" "}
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
            {loadingMore ? "Memuat..." : "Muat lebih banyak"}
          </Button>
        </div>
      )}
    </div>
  );
}
