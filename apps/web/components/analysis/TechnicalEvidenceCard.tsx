import type { FeatureRow, TechnicalAnalysis } from "../../lib/contracts/analysis";
import { qualityNoteCopy, readableCode } from "../../lib/product/copy";
import { IndicatorContext } from "./IndicatorContext";

export function TechnicalEvidenceCard({
  technicalAnalysis,
  features,
}: {
  technicalAnalysis: TechnicalAnalysis;
  features: FeatureRow;
}) {
  return (
    <section className="vs-card" aria-labelledby="technical-evidence-heading">
      <h2 id="technical-evidence-heading" className="vs-card__title">Technical Evidence</h2>
      <TechnicalEvidenceContent technicalAnalysis={technicalAnalysis} features={features} />
    </section>
  );
}

export function TechnicalEvidenceContent({
  technicalAnalysis,
  features,
}: {
  technicalAnalysis: TechnicalAnalysis;
  features: FeatureRow;
}) {
  return (
    <>
      <h3 className="vs-subheading">Rule Contributions</h3>
      {technicalAnalysis.contributions.length === 0 ? (
        <p className="vs-empty-note">No active rules.</p>
      ) : (
        <ul className="vs-list">
          {technicalAnalysis.contributions.map((contribution) => (
            <li key={contribution.rule_id}>
              {readableCode(contribution.rule_id)}{" "}
              <strong>{contribution.score > 0 ? `+${contribution.score}` : contribution.score}</strong>
            </li>
          ))}
        </ul>
      )}
      <h3 className="vs-subheading">Quality Notes</h3>
      {technicalAnalysis.quality_notes.length === 0 ? (
        <p className="vs-empty-note">No additional notes.</p>
      ) : (
        <ul className="vs-list">
          {technicalAnalysis.quality_notes.map((code) => <li key={code}>{qualityNoteCopy(code)}</li>)}
        </ul>
      )}
      <h3 className="vs-subheading">Key Indicators</h3>
      <IndicatorContext features={features} />
    </>
  );
}
