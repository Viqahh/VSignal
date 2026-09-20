"use client";

import { Select } from "../../components/ui/Select";
import { Button } from "../../components/ui/Button";
import { Skeleton } from "../../components/ui/Skeleton";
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

  const canReview = file !== null && !clientError && result.status !== "loading";

  return (
    <div>
      <h1 style={{ marginBottom: 16 }}>Review Chart</h1>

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
            options={SUPPORTED_SYMBOLS.map((value) => ({ value, label: value }))}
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

        <div style={{ height: 16 }} />

        <UploadZone onFileSelected={selectFile} previewUrl={previewUrl} />

        {clientError && (
          <div className="vs-notice vs-notice--danger" role="alert" style={{ marginTop: 12 }}>
            {clientError}
          </div>
        )}

        <div style={{ height: 16 }} />

        <Button
          type="button"
          onClick={runReview}
          disabled={!canReview}
          aria-busy={result.status === "loading"}
        >
          {result.status === "loading" ? "Membaca chart..." : "Review Chart dengan AI"}
        </Button>
      </section>

      <div style={{ height: 16 }} />

      {result.status === "loading" && (
        <section className="vs-card" aria-busy="true" aria-live="polite">
          <Skeleton height={18} width="40%" />
          <div style={{ height: 12 }} />
          <Skeleton height={80} />
        </section>
      )}

      {result.status === "error" && (
        <section className="vs-card" aria-live="polite">
          <div className="vs-notice vs-notice--danger" role="alert">
            {chartUploadErrorCopy(result.errorCode ?? undefined)}
          </div>
          <Button type="button" variant="secondary" onClick={runReview} style={{ marginTop: 12 }}>
            Coba Lagi
          </Button>
        </section>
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
