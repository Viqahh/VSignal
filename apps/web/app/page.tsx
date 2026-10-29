"use client";

import { useEffect, useRef } from "react";
import { AnalysisControlPanel } from "../components/analysis/AnalysisControlPanel";
import { AnalysisErrorNotice } from "../components/analysis/AnalysisErrorNotice";
import { CrossAssetNotice } from "../components/signal-ai/CrossAssetNotice";
import { CrossAssetResultView } from "../components/signal-ai/CrossAssetResultView";
import { SignalAiResultView } from "../components/signal-ai/SignalAiResultView";
import { useSignalAiWorkflow } from "../components/signal-ai/useSignalAiWorkflow";
import { SaveToHistoryButton } from "../components/history/SaveToHistoryButton";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../components/ui/StateCard";
import { crossAssetErrorCopy } from "../lib/product/copy";
import { SIGNAL_AI_DISCLOSURE } from "../lib/product/disclosures";

/**
 * The Analysis surface.
 *
 * It runs the same canonical v3 / cross-asset workflow as `/signal-ai`
 * through `useSignalAiWorkflow`, so an equivalent selection produces the
 * same Market Bias, Technical Signal, Final Decision and risk levels on
 * both pages. The difference is presentation only: this page exposes
 * market and timeframe and renders the result views in `quick` mode,
 * while `/signal-ai` exposes trading style and strategy family and
 * renders the full diagnostics. The trading style here is derived from
 * the selected timeframe inside the workflow (`autoStyle`) rather than
 * re-derived on the page, so the two surfaces cannot drift apart.
 */
export default function Home() {
  const {
    market,
    marketOptions,
    selectedOption,
    isCrypto,
    timeframe,
    timeframeOptions,
    setMarket,
    setTimeframe,
    analysis,
    explanation,
    retryExplanation,
    runAnalysis,
    saveState,
    canSave,
    saveToHistory,
  } = useSignalAiWorkflow({ autoStyle: true });

  const resultHeadingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (analysis.status === "success") {
      resultHeadingRef.current?.focus();
    }
  }, [analysis.status]);

  return (
    <div className="vs-stack">
      <PageHeader
        title="Analysis"
        lead="Concise deterministic analysis and risk scenarios for supported markets."
      />

      <div className="vs-disclosure" data-testid="analysis-disclosure">
        {SIGNAL_AI_DISCLOSURE}
      </div>

      <AnalysisControlPanel
        market={market}
        marketOptions={marketOptions}
        timeframe={timeframe}
        timeframeOptions={timeframeOptions}
        onMarketChange={setMarket}
        onTimeframeChange={setTimeframe}
        onAnalyze={() => {
          void runAnalysis();
        }}
        loading={analysis.status === "loading"}
        analyzable={selectedOption.analyzable}
        isCrypto={isCrypto}
      />

      {!isCrypto && <CrossAssetNotice option={selectedOption} />}

      {selectedOption.analyzable && analysis.status === "idle" && (
        <StateCard
          title="No analysis yet"
          body={
            "Select a market and timeframe, then choose “Run Analysis” to load market data and results."
          }
        />
      )}

      {selectedOption.analyzable && analysis.status === "loading" && <LoadingCard />}

      {selectedOption.analyzable &&
        analysis.status === "error" &&
        (isCrypto ? (
          <AnalysisErrorNotice code={analysis.errorCode} onRetry={runAnalysis} />
        ) : (
          <StateCard
            tone="danger"
            title="Analysis could not be loaded"
            body={crossAssetErrorCopy(analysis.errorCode ?? undefined)}
            actions={
              <Button type="button" variant="secondary" onClick={() => void runAnalysis()}>
                Try Again
              </Button>
            }
          />
        ))}

      {selectedOption.analyzable && analysis.status === "success" && analysis.data && (
        <div className="vs-stack">
          <h2 ref={resultHeadingRef} tabIndex={-1} className="vs-sr-only">
            Analysis results loaded
          </h2>
          {analysis.data.kind === "CRYPTO" ? (
            <SignalAiResultView
              mode="quick"
              analysis={analysis.data.analysis}
              explanation={explanation.data}
              explanationState={explanation.status}
              onRetryExplanation={() => void retryExplanation()}
            />
          ) : (
            <CrossAssetResultView
              mode="quick"
              analysis={analysis.data.analysis}
              explanationState={explanation.status}
              onRetryExplanation={() => void retryExplanation()}
            />
          )}
          <SaveToHistoryButton
            saveState={saveState}
            canSave={canSave}
            onSave={() => {
              void saveToHistory();
            }}
          />
        </div>
      )}
    </div>
  );
}
