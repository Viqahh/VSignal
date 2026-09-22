"use client";

import { useEffect, useRef } from "react";
import { AnalysisControlPanel } from "../components/analysis/AnalysisControlPanel";
import { MarketOverviewCard } from "../components/analysis/MarketOverviewCard";
import { TechnicalAnalysisCard } from "../components/analysis/TechnicalAnalysisCard";
import { RiskScenarioCard } from "../components/analysis/RiskScenarioCard";
import { ExplanationPanel } from "../components/analysis/ExplanationPanel";
import { AnalysisErrorNotice } from "../components/analysis/AnalysisErrorNotice";
import { PageHeader } from "../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../components/ui/StateCard";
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
    <div className="vs-stack">
      <PageHeader
        title="Analisis"
        lead="Analisis teknikal deterministik dan skenario risiko untuk pasar yang didukung."
      />

      <AnalysisControlPanel
        symbol={symbol}
        timeframe={timeframe}
        onSymbolChange={setSymbol}
        onTimeframeChange={setTimeframe}
        onAnalyze={runAnalysis}
        loading={analysis.status === "loading"}
      />

      {analysis.status === "idle" && (
        <StateCard
          title="Belum ada analisis"
          body={
            "Pilih simbol dan timeframe, lalu tekan \u201cAnalisis Sekarang\u201d untuk memuat data pasar dan hasil analisis."
          }
        />
      )}

      {analysis.status === "loading" && <LoadingCard />}

      {analysis.status === "error" && (
        <AnalysisErrorNotice code={analysis.errorCode} onRetry={runAnalysis} />
      )}

      {analysis.status === "success" && analysis.data && (
        <div className="vs-stack">
          <h2 ref={resultHeadingRef} tabIndex={-1} className="vs-sr-only">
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
