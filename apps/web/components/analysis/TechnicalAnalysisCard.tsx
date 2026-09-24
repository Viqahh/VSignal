import type { FeatureRow, TechnicalAnalysis } from "../../lib/contracts/analysis";
import { formatSignalStrength } from "../../lib/format/percent";
import { DIRECTION_LABEL } from "../../lib/product/copy";
import { TECHNICAL_ANALYSIS_DISCLOSURE } from "../../lib/product/disclosures";
import { TechnicalEvidenceContent } from "./TechnicalEvidenceCard";

export function TechnicalAnalysisCard({
  technicalAnalysis,
  features,
  showEvidence = true,
}: {
  technicalAnalysis: TechnicalAnalysis;
  features?: FeatureRow;
  showEvidence?: boolean;
}) {
  return (
    <section className="vs-card" aria-labelledby="technical-analysis-heading">
      <h2 id="technical-analysis-heading" className="vs-card__title">
        Technical Analysis
      </h2>

      {/* The decision-support summary, readable before any indicator. */}
      <div className="vs-setup">
        <span className="vs-setup__group">
          <span className="vs-setup__label">Technical Signal</span>
          <span
            className="vs-badge"
            data-direction={technicalAnalysis.technical_bias}
          >
            {DIRECTION_LABEL[technicalAnalysis.technical_bias]}
          </span>
        </span>
        <span className="vs-setup__group">
          <span className="vs-setup__label">Signal Strength</span>
          <span className="vs-setup__value">
            {formatSignalStrength(technicalAnalysis.signal_strength)}
          </span>
        </span>
        <span className="vs-setup__group">
          <span className="vs-setup__label">Technical Score</span>
          <span className="vs-setup__value">
            {technicalAnalysis.technical_score ?? "—"}
          </span>
        </span>
      </div>

      {showEvidence && features && (
        <TechnicalEvidenceContent technicalAnalysis={technicalAnalysis} features={features} />
      )}

      <div className="vs-disclosure">{TECHNICAL_ANALYSIS_DISCLOSURE}</div>
    </section>
  );
}
