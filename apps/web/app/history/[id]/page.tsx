"use client";

import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { getHistoryDetail, ApiError } from "../../../lib/api/client";
import { MarketOverviewCard } from "../../../components/analysis/MarketOverviewCard";
import { TechnicalAnalysisCard } from "../../../components/analysis/TechnicalAnalysisCard";
import { RiskScenarioCard } from "../../../components/analysis/RiskScenarioCard";
import { ExplanationResultView } from "../../../components/analysis/ExplanationPanel";
import { ChartReviewResultView } from "../../../components/chart-review/ChartReviewResultView";
import { JournalNote } from "../../../components/history/JournalNote";
import { Skeleton } from "../../../components/ui/Skeleton";
import { AI_EXPLANATION_DISCLOSURE } from "../../../lib/product/disclosures";
import type { HistoryEntryDetail } from "../../../lib/contracts/history";
import type { DecisionSupportAnalysis } from "../../../lib/contracts/analysis";
import type { ExplanationHttpResponse } from "../../../lib/contracts/explanation";
import type { ChartReviewResult } from "../../../lib/contracts/chartReview";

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
        setErrorCode(error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR");
        setStatus("error");
      });
  }, [id]);

  return (
    <div>
      <h1 style={{ marginBottom: 16 }}>Detail Riwayat</h1>

      {status === "loading" && (
        <section className="vs-card" aria-busy="true" aria-live="polite">
          <Skeleton height={18} width="40%" />
          <div style={{ height: 12 }} />
          <Skeleton height={80} />
        </section>
      )}

      {status === "error" && (
        <section className="vs-card" aria-live="polite">
          <div className="vs-notice vs-notice--danger" role="alert">
            {errorCode === "HISTORY_NOT_FOUND"
              ? "Riwayat tidak ditemukan."
              : "Riwayat sedang tidak tersedia."}
          </div>
        </section>
      )}

      {status === "success" && entry && (
        <div>
          {entry.artifact_type === "ANALYSIS" &&
            (() => {
              const artifact = entry.artifact as DecisionSupportAnalysis;
              return (
                <>
                  <span className="vs-history-detail-label">Snapshot Historis</span>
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
                  <span className="vs-history-detail-label">Snapshot Historis</span>
                  <MarketOverviewCard overview={artifact.analysis.market_overview} />
                  <TechnicalAnalysisCard
                    technicalAnalysis={artifact.analysis.technical_analysis}
                    features={artifact.analysis.market_overview.features}
                  />
                  <RiskScenarioCard riskScenario={artifact.analysis.risk_scenario} />
                  <section className="vs-card" aria-labelledby="history-ai-explanation-heading">
                    <span className="vs-ai-tag">AI · Non-authoritative</span>
                    <h2
                      id="history-ai-explanation-heading"
                      className="vs-card__title"
                      style={{ marginTop: 8 }}
                    >
                      AI Explanation (Historis)
                    </h2>
                    <ExplanationResultView result={artifact.ai_explanation} />
                    <div className="vs-disclosure">{AI_EXPLANATION_DISCLOSURE}</div>
                  </section>
                </>
              );
            })()}

          {entry.artifact_type === "CHART_REVIEW" && (
            <ChartReviewResultView result={entry.artifact as ChartReviewResult} historical />
          )}

          <JournalNote entryId={entry.id} initialNote={entry.latest_note} />
        </div>
      )}
    </div>
  );
}
