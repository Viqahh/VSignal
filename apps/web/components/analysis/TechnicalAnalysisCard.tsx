import type {
  TechnicalAnalysis,
  FeatureRow,
} from "../../lib/contracts/analysis";
import { formatSignalStrength } from "../../lib/format/percent";
import {
  DIRECTION_LABEL,
  qualityNoteCopy,
  readableCode,
} from "../../lib/product/copy";
import { TECHNICAL_ANALYSIS_DISCLOSURE } from "../../lib/product/disclosures";
import { IndicatorContext } from "./IndicatorContext";

export function TechnicalAnalysisCard({
  technicalAnalysis,
  features,
}: {
  technicalAnalysis: TechnicalAnalysis;
  features: FeatureRow;
}) {
  return (
    <section className="vs-card" aria-labelledby="technical-analysis-heading">
      <h2 id="technical-analysis-heading" className="vs-card__title">
        Technical Analysis
      </h2>

      {/* The decision-support summary, readable before any indicator. */}
      <div className="vs-setup">
        <span className="vs-setup__group">
          <span className="vs-setup__label">Technical Bias</span>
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

      <h3 className="vs-subheading">Kontribusi Aturan</h3>
      {technicalAnalysis.contributions.length === 0 ? (
        <p className="vs-empty-note">Tidak ada aturan yang aktif.</p>
      ) : (
        <ul className="vs-list">
          {technicalAnalysis.contributions.map((contribution) => (
            <li key={contribution.rule_id}>
              {readableCode(contribution.rule_id)}{" "}
              <strong>
                {contribution.score > 0
                  ? `+${contribution.score}`
                  : contribution.score}
              </strong>
            </li>
          ))}
        </ul>
      )}

      <h3 className="vs-subheading">Catatan Kualitas</h3>
      {technicalAnalysis.quality_notes.length === 0 ? (
        <p className="vs-empty-note">Tidak ada catatan tambahan.</p>
      ) : (
        <ul className="vs-list">
          {technicalAnalysis.quality_notes.map((code) => (
            <li key={code}>{qualityNoteCopy(code)}</li>
          ))}
        </ul>
      )}

      <h3 className="vs-subheading">Indikator Utama</h3>
      <IndicatorContext features={features} />

      <div className="vs-disclosure">{TECHNICAL_ANALYSIS_DISCLOSURE}</div>
    </section>
  );
}
