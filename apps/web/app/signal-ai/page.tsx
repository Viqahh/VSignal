"use client";

import { useEffect, useRef } from "react";
import { CrossAssetNotice } from "../../components/signal-ai/CrossAssetNotice";
import { CrossAssetResultView } from "../../components/signal-ai/CrossAssetResultView";
import { SignalAiControlPanel } from "../../components/signal-ai/SignalAiControlPanel";
import { SignalAiResultView } from "../../components/signal-ai/SignalAiResultView";
import { useSignalAiWorkflow } from "../../components/signal-ai/useSignalAiWorkflow";
import { SaveToHistoryButton } from "../../components/history/SaveToHistoryButton";
import { Button } from "../../components/ui/Button";
import { PageHeader } from "../../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../../components/ui/StateCard";
import { analysisV3ErrorCopy, crossAssetErrorCopy } from "../../lib/product/copy";
import { CROSS_ASSET_SCOPE_NOTE } from "../../lib/product/crossAssetCopy";
import { SIGNAL_AI_DISCLOSURE } from "../../lib/product/disclosures";

/**
 * A9C (D128) supervisor Signal AI demo.
 *
 * A new sibling surface over the accepted `GET /api/v3/analysis/{symbol}`
 * boundary -- the full A9 multi-strategy domain (four symbols, seven
 * timeframes, four trading styles, six strategy families including
 * deterministic `AUTO` routing and Alpha Vantage-backed `NEWS`). It does
 * not modify, replace, or change the semantics of the accepted legacy
 * `/`, `/scanner`, `/history`, or `/chart-review` pages, and is
 * deliberately not wired to Explanation/History/Chart Review: those
 * contracts are v1 artifacts and their compatibility with the v3 artifact
 * has not been proven.
 *
 * The grouped selector spans the supervisor universe. Crypto continues to
 * use v3; cross-assets use their dedicated capability-sealed boundary.
 */
export default function SignalAiPage() {
  const {
    market,
    marketOptions,
    catalogStatus,
    selectedOption,
    isCrypto,
    timeframe,
    timeframeOptions,
    tradingStyle,
    styleOptions,
    strategyFamily,
    strategyOptions,
    setMarket,
    setTimeframe,
    setTradingStyle,
    setStrategyFamily,
    analysis,
    explanation,
    retryExplanation,
    runAnalysis,
    saveState,
    canSave,
    saveToHistory,
  } = useSignalAiWorkflow();

  const resultHeadingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (analysis.status === "success") {
      resultHeadingRef.current?.focus();
    }
  }, [analysis.status]);

  return (
    <div className="vs-stack">
      <PageHeader
        title="Signal AI"
        lead="Deterministic multi-strategy analysis with risk-qualified decisions for supported markets."
      />

      <div className="vs-disclosure" data-testid="signal-ai-disclosure">
        {SIGNAL_AI_DISCLOSURE}
      </div>

      {catalogStatus !== "ready" && (
        <StateCard
          tone={catalogStatus === "error" ? "danger" : undefined}
          title={catalogStatus === "error" ? "Other markets unavailable" : "Loading other markets"}
          body={catalogStatus === "error"
            ? "The market catalog could not be loaded. Reload this page to retry; Forex, Metals, Energy, and Equity Indices may be missing until it succeeds."
            : "Loading Forex, Metals, Energy, and Equity Indices."}
        />
      )}

      <SignalAiControlPanel
        market={market}
        marketOptions={marketOptions}
        timeframe={timeframe}
        timeframeOptions={timeframeOptions}
        tradingStyle={tradingStyle}
        styleOptions={styleOptions}
        strategyFamily={strategyFamily}
        strategyOptions={strategyOptions}
        onMarketChange={setMarket}
        onTimeframeChange={setTimeframe}
        onTradingStyleChange={setTradingStyle}
        onStrategyFamilyChange={setStrategyFamily}
        onAnalyze={() => {
          void runAnalysis();
        }}
        loading={analysis.status === "loading"}
        analyzable={selectedOption.analyzable}
      />

      <p className="vs-meta" data-testid="cross-asset-scope-note">
        {CROSS_ASSET_SCOPE_NOTE}
      </p>

      {!isCrypto && <CrossAssetNotice option={selectedOption} />}

      {selectedOption.analyzable && analysis.status === "idle" && (
        <StateCard
          title="No analysis yet"
          body={
            "Select a market, timeframe, trading style, and strategy, then choose “Run Signal Analysis”."
          }
        />
      )}

      {selectedOption.analyzable && analysis.status === "loading" && (
        <LoadingCard testId="signal-ai-loading" />
      )}

      {selectedOption.analyzable && analysis.status === "error" && (
        <StateCard
          tone="danger"
          title="Analysis could not be loaded"
          body={
            isCrypto
              ? analysisV3ErrorCopy(analysis.errorCode ?? undefined)
              : crossAssetErrorCopy(analysis.errorCode ?? undefined)
          }
          actions={
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                void runAnalysis();
              }}
            >
              Try Again
            </Button>
          }
        />
      )}

      {selectedOption.analyzable && analysis.status === "success" && analysis.data && (
        <div>
          <h2 ref={resultHeadingRef} tabIndex={-1} className="vs-sr-only">
            Signal analysis results loaded
          </h2>
          {analysis.data.kind === "CRYPTO" ? (
            <>
              <SignalAiResultView
                analysis={analysis.data.analysis}
                explanation={explanation.data}
                explanationState={explanation.status}
                onRetryExplanation={() => void retryExplanation()}
              />
              <SaveToHistoryButton
                saveState={saveState}
                canSave={canSave}
                onSave={() => {
                  void saveToHistory();
                }}
              />
            </>
          ) : (
            <>
              <CrossAssetResultView
                analysis={analysis.data.analysis}
                explanationState={explanation.status}
                onRetryExplanation={() => void retryExplanation()}
              />
              <SaveToHistoryButton
                saveState={saveState}
                canSave={canSave}
                onSave={() => {
                  void saveToHistory();
                }}
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}
