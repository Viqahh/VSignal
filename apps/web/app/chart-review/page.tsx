"use client";

import { Button } from "../../components/ui/Button";
import { MarketSelect } from "../../components/ui/MarketSelect";
import { TimeframeSelect } from "../../components/ui/TimeframeSelect";
import { PageHeader } from "../../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../../components/ui/StateCard";
import { UploadZone } from "../../components/chart-review/UploadZone";
import { ChartReviewResultView } from "../../components/chart-review/ChartReviewResultView";
import { useChartReviewWorkflow } from "../../components/chart-review/useChartReviewWorkflow";
import { SaveToHistoryButton } from "../../components/history/SaveToHistoryButton";
import { chartUploadErrorCopy } from "../../lib/product/copy";

export default function ChartReviewPage() {
  const {
    market,
    marketOptions,
    timeframe,
    timeframeOptions,
    setMarket,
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
        <div className="grid gap-5 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)]">
          <MarketSelect
            id="chart-market-select"
            label="Pasar"
            value={market}
            options={marketOptions}
            onChange={setMarket}
          />
          <TimeframeSelect
            id="chart-timeframe-select"
            value={timeframe}
            onChange={(value) => setTimeframe(value as typeof timeframe)}
            options={timeframeOptions.map((value) => ({
              value,
              label: value,
            }))}
            disabled={timeframeOptions.length <= 1}
          />
        </div>

        {timeframeOptions.length === 1 && (
          <p className="mt-4 rounded-lg border border-border bg-background/40 px-4 py-3 text-xs text-secondary-foreground">
            Interval tetap: Review Chart menggunakan satu interval OHLC yang telah terverifikasi untuk market ini.
          </p>
        )}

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
