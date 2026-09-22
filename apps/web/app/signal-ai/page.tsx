"use client";

import { useEffect, useRef } from "react";
import { SignalAiControlPanel } from "../../components/signal-ai/SignalAiControlPanel";
import { SignalAiResultView } from "../../components/signal-ai/SignalAiResultView";
import { useSignalAiWorkflow } from "../../components/signal-ai/useSignalAiWorkflow";
import { Button } from "../../components/ui/Button";
import { Notice } from "../../components/ui/Notice";
import { Skeleton } from "../../components/ui/Skeleton";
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
    <div>
      <h1 style={{ marginBottom: 8 }}>Signal AI</h1>
      <p style={{ marginTop: 0, marginBottom: 16 }}>
        Analisis multi-strategy deterministik (v3) untuk pengujian fungsional
        tersupervisi.
      </p>

      <div className="vs-disclosure" data-testid="signal-ai-disclosure" style={{ marginBottom: 16 }}>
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

      <div style={{ height: 16 }} />

      {analysis.status === "idle" && (
        <section className="vs-card">
          <p style={{ margin: 0 }}>
            Pilih simbol, timeframe, trading style, dan strategy, lalu tekan
            &ldquo;Analisis Signal&rdquo;.
          </p>
        </section>
      )}

      {analysis.status === "loading" && (
        <section className="vs-card" aria-busy="true" aria-live="polite" data-testid="signal-ai-loading">
          <Skeleton height={18} width="40%" />
          <div style={{ height: 12 }} />
          <Skeleton height={80} />
        </section>
      )}

      {analysis.status === "error" && (
        <section className="vs-card">
          <Notice tone="danger">{analysisV3ErrorCopy(analysis.errorCode ?? undefined)}</Notice>
          <div style={{ height: 12 }} />
          <Button
            type="button"
            variant="secondary"
            onClick={() => {
              void runAnalysis();
            }}
          >
            Coba lagi
          </Button>
        </section>
      )}

      {analysis.status === "success" && analysis.data && (
        <div>
          <h2 ref={resultHeadingRef} tabIndex={-1} style={{ position: "absolute", left: -9999 }}>
            Hasil analisis signal dimuat
          </h2>
          <SignalAiResultView analysis={analysis.data} />
        </div>
      )}
    </div>
  );
}
