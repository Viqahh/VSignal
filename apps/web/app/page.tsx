"use client";

import { useEffect, useRef } from "react";
import { AnalysisControlPanel } from "../components/analysis/AnalysisControlPanel";
import { MarketOverviewCard } from "../components/analysis/MarketOverviewCard";
import { TechnicalAnalysisCard } from "../components/analysis/TechnicalAnalysisCard";
import { RiskScenarioCard } from "../components/analysis/RiskScenarioCard";
import { ExplanationPanel } from "../components/analysis/ExplanationPanel";
import { AnalysisErrorNotice } from "../components/analysis/AnalysisErrorNotice";
import { Skeleton } from "../components/ui/Skeleton";
import { SaveToHistoryButton } from "../components/history/SaveToHistoryButton";
import { useAnalysisWorkflow } from "../components/analysis/useAnalysisWorkflow";

export default function Home() {
  const {
    symbol,
    timeframe,
    setSymbol,
    setTimeframe,
    analysis,
    explanation,
    snapshotReplaced,
    runAnalysis,
    runExplanation,
    savable,
    saveState,
    saveCurrentToHistory,
  } = useAnalysisWorkflow();

  const resultHeadingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (analysis.status === "success") {
      resultHeadingRef.current?.focus();
    }
  }, [analysis.status]);

  return (
    <div>
      <h1 style={{ marginBottom: 16 }}>Analisis</h1>

      <AnalysisControlPanel
        symbol={symbol}
        timeframe={timeframe}
        onSymbolChange={setSymbol}
        onTimeframeChange={setTimeframe}
        onAnalyze={runAnalysis}
        loading={analysis.status === "loading"}
      />

      <div style={{ height: 16 }} />

      {analysis.status === "idle" && (
        <section className="vs-card">
          <p style={{ color: "var(--muted)", margin: 0 }}>
            Pilih simbol dan timeframe, lalu tekan &ldquo;Analisis Sekarang&rdquo; untuk memuat
            data pasar dan hasil analisis.
          </p>
        </section>
      )}

      {analysis.status === "loading" && (
        <section className="vs-card" aria-busy="true" aria-live="polite">
          <Skeleton height={18} width="40%" />
          <div style={{ height: 12 }} />
          <Skeleton height={80} />
        </section>
      )}

      {analysis.status === "error" && (
        <AnalysisErrorNotice code={analysis.errorCode} onRetry={runAnalysis} />
      )}

      {analysis.status === "success" && analysis.data && (
        <div>
          <h2 ref={resultHeadingRef} tabIndex={-1} style={{ position: "absolute", left: -9999 }}>
            Hasil analisis dimuat
          </h2>
          <MarketOverviewCard overview={analysis.data.market_overview} />
          <TechnicalAnalysisCard
            technicalAnalysis={analysis.data.technical_analysis}
            features={analysis.data.market_overview.features}
          />
          <RiskScenarioCard riskScenario={analysis.data.risk_scenario} />
          <ExplanationPanel
            explanation={explanation}
            canRequest={analysis.status === "success"}
            snapshotReplaced={snapshotReplaced}
            onRequest={runExplanation}
          />
          <SaveToHistoryButton
            saveState={saveState}
            canSave={savable !== null}
            onSave={() => {
              void saveCurrentToHistory();
            }}
          />
        </div>
      )}
    </div>
  );
}
