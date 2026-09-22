"use client";

import { useEffect, useRef } from "react";
import { SignalAiControlPanel } from "../../components/signal-ai/SignalAiControlPanel";
import { SignalAiResultView } from "../../components/signal-ai/SignalAiResultView";
import { useSignalAiWorkflow } from "../../components/signal-ai/useSignalAiWorkflow";
import { Button } from "../../components/ui/Button";
import { PageHeader } from "../../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../../components/ui/StateCard";
import { analysisV3ErrorCopy } from "../../lib/product/copy";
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
 */
export default function SignalAiPage() {
  const {
    symbol,
    timeframe,
    tradingStyle,
    strategyFamily,
    setSymbol,
    setTimeframe,
    setTradingStyle,
    setStrategyFamily,
    analysis,
    runAnalysis,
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
        lead="Analisis multi-strategy deterministik (v3) untuk pengujian fungsional tersupervisi."
      />

      <div className="vs-disclosure" data-testid="signal-ai-disclosure">
        {SIGNAL_AI_DISCLOSURE}
      </div>

      <SignalAiControlPanel
        symbol={symbol}
        timeframe={timeframe}
        tradingStyle={tradingStyle}
        strategyFamily={strategyFamily}
        onSymbolChange={setSymbol}
        onTimeframeChange={setTimeframe}
        onTradingStyleChange={setTradingStyle}
        onStrategyFamilyChange={setStrategyFamily}
        onAnalyze={() => {
          void runAnalysis();
        }}
        loading={analysis.status === "loading"}
      />

      {analysis.status === "idle" && (
        <StateCard
          title="Belum ada analisis"
          body={
            "Pilih simbol, timeframe, trading style, dan strategy, lalu tekan \u201cAnalisis Signal\u201d."
          }
        />
      )}

      {analysis.status === "loading" && (
        <LoadingCard testId="signal-ai-loading" />
      )}

      {analysis.status === "error" && (
        <StateCard
          tone="danger"
          title="Analisis gagal dimuat"
          body={analysisV3ErrorCopy(analysis.errorCode ?? undefined)}
          actions={
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                void runAnalysis();
              }}
            >
              Coba lagi
            </Button>
          }
        />
      )}

      {analysis.status === "success" && analysis.data && (
        <div>
          <h2 ref={resultHeadingRef} tabIndex={-1} className="vs-sr-only">
            Hasil analisis signal dimuat
          </h2>
          <SignalAiResultView analysis={analysis.data} />
        </div>
      )}
    </div>
  );
}
