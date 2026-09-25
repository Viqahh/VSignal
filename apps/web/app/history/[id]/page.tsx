"use client";

import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { getHistoryDetail, ApiError } from "../../../lib/api/client";
import { MarketOverviewCard } from "../../../components/analysis/MarketOverviewCard";
import { TechnicalAnalysisCard } from "../../../components/analysis/TechnicalAnalysisCard";
import { RiskScenarioCard } from "../../../components/analysis/RiskScenarioCard";
import { ExplanationResultView } from "../../../components/analysis/ExplanationPanel";
import { ChartReviewResultView } from "../../../components/chart-review/ChartReviewResultView";
import { CrossAssetResultView } from "../../../components/signal-ai/CrossAssetResultView";
import { SignalAiResultView } from "../../../components/signal-ai/SignalAiResultView";
import { JournalNote } from "../../../components/history/JournalNote";
import { PageHeader } from "../../../components/ui/PageHeader";
import { LoadingCard, StateCard } from "../../../components/ui/StateCard";
import { AI_EXPLANATION_DISCLOSURE } from "../../../lib/product/disclosures";
import type { HistoryEntryDetail } from "../../../lib/contracts/history";
import type { DecisionSupportAnalysis } from "../../../lib/contracts/analysis";
import type { ExplanationHttpResponse } from "../../../lib/contracts/explanation";
import type { ChartReviewResult } from "../../../lib/contracts/chartReview";
import type { CrossAssetAnalysis } from "../../../lib/contracts/crossAssetAnalysis";
import type { DecisionSupportAnalysisV3 } from "../../../lib/contracts/analysisV3";

type Status = "loading" | "success" | "error";

export default function HistoryDetailPage() {
  const params = useParams<{ id: string }>();
  // Keyed so navigating between two different historical entries
  // remounts this content freshly -- state resets to its initial
  // "loading" value naturally, with no synchronous setState in an
  // effect required for that reset.
  return <HistoryDetailContent key={params.id} id={params.id} />;
}

function HistoryDetailContent({ id }: { id: string }) {
  const [status, setStatus] = useState<Status>("loading");
  const [entry, setEntry] = useState<HistoryEntryDetail | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const requestId = useRef(0);

  useEffect(() => {
    const currentId = ++requestId.current;
    getHistoryDetail(id)
      .then((data) => {
        if (requestId.current !== currentId) return;
        setEntry(data);
        setStatus("success");
      })
      .catch((error) => {
        if (requestId.current !== currentId) return;
        setErrorCode(
          error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR",
        );
        setStatus("error");
      });
  }, [id]);

  return (
    <div className="vs-stack">
      <PageHeader
        title="History Detail"
        lead="A saved snapshot, displayed exactly as it was stored."
      />

      {status === "loading" && <LoadingCard />}

      {status === "error" && (
        <StateCard
          tone="danger"
          title={
            errorCode === "HISTORY_NOT_FOUND"
              ? "History entry not found"
              : "History could not be loaded"
          }
          body={
            errorCode === "HISTORY_NOT_FOUND"
              ? "The requested history entry was not found."
              : "History is currently unavailable."
          }
        />
      )}

      {status === "success" && entry && (
        <div className="vs-stack">
          {entry.artifact_type === "ANALYSIS" &&
            (() => {
              const artifact = entry.artifact as DecisionSupportAnalysis;
              return (
                <>
                  <span className="vs-history-detail-label">
                    Historical Snapshot
                  </span>
                  <MarketOverviewCard overview={artifact.market_overview} />
                  <TechnicalAnalysisCard
                    technicalAnalysis={artifact.technical_analysis}
                    features={artifact.market_overview.features}
                  />
                  <RiskScenarioCard riskScenario={artifact.risk_scenario} />
                </>
              );
            })()}

          {entry.artifact_type === "EXPLANATION" &&
            (() => {
              const artifact = entry.artifact as ExplanationHttpResponse;
              return (
                <>
                  <span className="vs-history-detail-label">
                    Historical Snapshot
                  </span>
                  <MarketOverviewCard
                    overview={artifact.analysis.market_overview}
                  />
                  <TechnicalAnalysisCard
                    technicalAnalysis={artifact.analysis.technical_analysis}
                    features={artifact.analysis.market_overview.features}
                  />
                  <RiskScenarioCard
                    riskScenario={artifact.analysis.risk_scenario}
                  />
                  <section
                    className="vs-card"
                    aria-labelledby="history-ai-explanation-heading"
                  >
                    <span className="vs-ai-tag">AI · Non-authoritative</span>
                    <h2
                      id="history-ai-explanation-heading"
                      className="vs-card__title"
                      style={{ marginTop: 8 }}
                    >
                      AI Explanation (Historical)
                    </h2>
                    <ExplanationResultView result={artifact.ai_explanation} />
                    <div className="vs-disclosure">
                      {AI_EXPLANATION_DISCLOSURE}
                    </div>
                  </section>
                </>
              );
            })()}

          {entry.artifact_type === "CHART_REVIEW" && (
            <ChartReviewResultView
              result={entry.artifact as ChartReviewResult}
              historical
            />
          )}

          {entry.artifact_type === "CROSS_ASSET_ANALYSIS" && (
            <>
              <span className="vs-history-detail-label">Saved Snapshot</span>
              <CrossAssetResultView analysis={entry.artifact as CrossAssetAnalysis} />
            </>
          )}

          {entry.artifact_type === "ANALYSIS_V3" && (
            <>
              <span className="vs-history-detail-label">Saved Snapshot</span>
              <SignalAiResultView analysis={entry.artifact as DecisionSupportAnalysisV3} />
            </>
          )}

          <JournalNote entryId={entry.id} initialNote={entry.latest_note} />
        </div>
      )}
    </div>
  );
}
