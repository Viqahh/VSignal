"use client";

import { useEffect, useRef } from "react";
import { AnalysisControlPanel } from "../components/analysis/AnalysisControlPanel";
import { MarketOverviewCard } from "../components/analysis/MarketOverviewCard";
import { TechnicalAnalysisCard } from "../components/analysis/TechnicalAnalysisCard";
import { TechnicalEvidenceCard } from "../components/analysis/TechnicalEvidenceCard";
import { AnalysisDetailsCard } from "../components/analysis/AnalysisDetailsCard";
import { RiskScenarioCard } from "../components/analysis/RiskScenarioCard";
import { ExplanationPanel } from "../components/analysis/ExplanationPanel";
import { AnalysisErrorNotice } from "../components/analysis/AnalysisErrorNotice";
import { PageHeader } from "../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../components/ui/StateCard";
import { SaveToHistoryButton } from "../components/history/SaveToHistoryButton";
import { useQuickAnalysisWorkflow } from "../components/analysis/useQuickAnalysisWorkflow";
import { CrossAssetNotice } from "../components/signal-ai/CrossAssetNotice";
import { CrossAssetResultView } from "../components/signal-ai/CrossAssetResultView";
import { Button } from "../components/ui/Button";
import { crossAssetErrorCopy } from "../lib/product/copy";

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
    cryptoAnalysis,
    crossAnalysis,
    crossExplanation,
    explanation,
    snapshotReplaced,
    runAnalysis,
    runExplanation,
    retryCrossExplanation,
    canSave,
    saveState,
    saveCurrentToHistory,
  } = useQuickAnalysisWorkflow();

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
        lead="Deterministic technical analysis and risk scenarios for supported markets."
      />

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

      {selectedOption.analyzable && analysis.status === "error" && (
        isCrypto ? (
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
        )
      )}

      {isCrypto && cryptoAnalysis.status === "success" && cryptoAnalysis.data && (
        <div className="vs-stack">
          <h2 ref={resultHeadingRef} tabIndex={-1} className="vs-sr-only">
            Analysis results loaded
          </h2>
          <MarketOverviewCard overview={cryptoAnalysis.data.market_overview} summaryOnly />
          <TechnicalAnalysisCard
            technicalAnalysis={cryptoAnalysis.data.technical_analysis}
            showEvidence={false}
          />
          <RiskScenarioCard riskScenario={cryptoAnalysis.data.risk_scenario} />
          <TechnicalEvidenceCard
            technicalAnalysis={cryptoAnalysis.data.technical_analysis}
            features={cryptoAnalysis.data.market_overview.features}
          />
          <ExplanationPanel
            explanation={explanation}
            canRequest={cryptoAnalysis.status === "success"}
            snapshotReplaced={snapshotReplaced}
            onRequest={runExplanation}
          />
          <AnalysisDetailsCard overview={cryptoAnalysis.data.market_overview} />
          <SaveToHistoryButton
            saveState={saveState}
            canSave={canSave}
            onSave={() => {
              void saveCurrentToHistory();
            }}
          />
        </div>
      )}

      {!isCrypto && crossAnalysis.status === "success" && crossAnalysis.data && (
        <div className="vs-stack">
          <h2 ref={resultHeadingRef} tabIndex={-1} className="vs-sr-only">
            Cross-asset analysis results loaded
          </h2>
          <CrossAssetResultView
            analysis={crossAnalysis.data}
            mode="quick"
            explanationState={crossExplanation.status}
            onRetryExplanation={() => void retryCrossExplanation()}
          />
          <SaveToHistoryButton
            saveState={saveState}
            canSave={canSave}
            onSave={() => void saveCurrentToHistory()}
          />
        </div>
      )}
    </div>
  );
}
