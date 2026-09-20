import type { TechnicalAnalysis, FeatureRow } from "../../lib/contracts/analysis";
import { formatSignalStrength } from "../../lib/format/percent";
import { DIRECTION_LABEL, qualityNoteCopy, readableCode } from "../../lib/product/copy";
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

      <div className="vs-grid" style={{ marginBottom: 16 }}>
        <div className="vs-stat">
          <span className="vs-stat__label">Technical Bias</span>
          <span className="vs-badge" data-direction={technicalAnalysis.technical_bias}>
            {DIRECTION_LABEL[technicalAnalysis.technical_bias]}
          </span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Technical Score</span>
          <span className="vs-stat__value">{technicalAnalysis.technical_score ?? "—"}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Signal Strength</span>
          <span className="vs-stat__value">{formatSignalStrength(technicalAnalysis.signal_strength)}</span>
        </div>
      </div>

      <h3 style={{ fontSize: 14, marginBottom: 8 }}>Kontribusi Aturan</h3>
      {technicalAnalysis.contributions.length === 0 ? (
        <p style={{ color: "var(--muted)", fontSize: 14 }}>Tidak ada aturan yang aktif.</p>
      ) : (
        <ul className="vs-list">
          {technicalAnalysis.contributions.map((contribution) => (
            <li key={contribution.rule_id} className="vs-notice">
              {readableCode(contribution.rule_id)}{" "}
              <strong>{contribution.score > 0 ? `+${contribution.score}` : contribution.score}</strong>
            </li>
          ))}
        </ul>
      )}

      <h3 style={{ fontSize: 14, margin: "16px 0 8px" }}>Catatan Kualitas</h3>
      {technicalAnalysis.quality_notes.length === 0 ? (
        <p style={{ color: "var(--muted)", fontSize: 14 }}>Tidak ada catatan tambahan.</p>
      ) : (
        <ul className="vs-list">
          {technicalAnalysis.quality_notes.map((code) => (
            <li key={code} className="vs-notice">
              {qualityNoteCopy(code)}
            </li>
          ))}
        </ul>
      )}

      <h3 style={{ fontSize: 14, margin: "16px 0 8px" }}>Indikator Utama</h3>
      <IndicatorContext features={features} />

      <div className="vs-disclosure">{TECHNICAL_ANALYSIS_DISCLOSURE}</div>
    </section>
  );
}
