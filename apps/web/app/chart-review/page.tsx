"use client";

import { Select } from "../../components/ui/Select";
import { Button } from "../../components/ui/Button";
import { PageHeader } from "../../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../../components/ui/StateCard";
import { UploadZone } from "../../components/chart-review/UploadZone";
import { ChartReviewResultView } from "../../components/chart-review/ChartReviewResultView";
import { useChartReviewWorkflow } from "../../components/chart-review/useChartReviewWorkflow";
import { SaveToHistoryButton } from "../../components/history/SaveToHistoryButton";
import {
  SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES,
  TIMEFRAME_OPTION_LABEL,
  isSupportedSymbol,
  isSupportedTimeframe,
} from "../../lib/product/constants";
import { chartUploadErrorCopy } from "../../lib/product/copy";

export default function ChartReviewPage() {
  const {
    symbol,
    timeframe,
    setSymbol,
    setTimeframe,
    file,
    previewUrl,
    clientError,
    selectFile,
    result,
    runReview,
    captureToken,
    saveState,
    saveCurrentToHistory,
  } = useChartReviewWorkflow();

  const canReview =
    file !== null && !clientError && result.status !== "loading";

  return (
    <div className="vs-stack">
      <PageHeader
        title="Review Chart"
        lead="Pilih konteks pasar, unggah gambar chart, lalu jalankan review."
      />

      <section className="vs-card">
        <div className="vs-control-panel">
          <Select
            id="chart-symbol-select"
            label="Simbol"
            value={symbol}
            onChange={(event) => {
              const value = event.target.value;
              if (isSupportedSymbol(value)) setSymbol(value);
            }}
            options={SUPPORTED_SYMBOLS.map((value) => ({
              value,
              label: value,
            }))}
          />
          <Select
            id="chart-timeframe-select"
            label="Timeframe"
            value={timeframe}
            onChange={(event) => {
              const value = event.target.value;
              if (isSupportedTimeframe(value)) setTimeframe(value);
            }}
            options={SUPPORTED_TIMEFRAMES.map((value) => ({
              value,
              label: TIMEFRAME_OPTION_LABEL[value],
            }))}
          />
        </div>

        <div style={{ height: "var(--s4)" }} />

        <UploadZone onFileSelected={selectFile} previewUrl={previewUrl} />

        {clientError && (
          <div
            className="vs-notice vs-notice--danger"
            role="alert"
            style={{ marginTop: "var(--s3)" }}
          >
            {clientError}
          </div>
        )}

        <div style={{ height: "var(--s4)" }} />

        <Button
          type="button"
          onClick={runReview}
          disabled={!canReview}
          aria-busy={result.status === "loading"}
        >
          {result.status === "loading"
            ? "Membaca chart..."
            : "Review Chart dengan AI"}
        </Button>
      </section>

      {result.status === "idle" && (
        <StateCard
          title="Belum ada review"
          body="Unggah gambar chart untuk simbol dan timeframe yang dipilih, lalu jalankan review."
        />
      )}

      {result.status === "loading" && <LoadingCard />}

      {result.status === "error" && (
        <StateCard
          tone="danger"
          title="Review chart gagal"
          body={chartUploadErrorCopy(result.errorCode ?? undefined)}
          actions={
            <Button type="button" variant="secondary" onClick={runReview}>
              Coba Lagi
            </Button>
          }
        />
      )}

      {result.status === "success" && result.data && (
        <>
          <ChartReviewResultView result={result.data} onRetry={runReview} />
          <SaveToHistoryButton
            saveState={saveState}
            canSave={captureToken !== null}
            onSave={() => {
              void saveCurrentToHistory();
            }}
          />
        </>
      )}
    </div>
  );
}
