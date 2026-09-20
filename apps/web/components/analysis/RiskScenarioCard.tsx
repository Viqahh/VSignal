import type { RiskScenario } from "../../lib/contracts/analysis";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { DIRECTION_LABEL, riskReasonCopy } from "../../lib/product/copy";
import { RISK_SCENARIO_DISCLOSURE } from "../../lib/product/disclosures";

export function RiskScenarioCard({ riskScenario }: { riskScenario: RiskScenario }) {
  return (
    <section className="vs-card" aria-labelledby="risk-scenario-heading">
      <h2 id="risk-scenario-heading" className="vs-card__title">
        System Risk Scenario
      </h2>

      {riskScenario.status === "UNAVAILABLE_NO_REFERENCE_ENTRY" ? (
        <>
          <div className="vs-notice vs-notice--warning" role="status">
            Skenario risiko belum tersedia karena reference entry pasar yang memenuhi kontrak
            belum tersedia.
          </div>
          <div className="vs-grid" style={{ marginTop: 14 }}>
            <div className="vs-stat">
              <span className="vs-stat__label">Harga Analisis</span>
              <span className="vs-stat__value">{formatDecimalOrDash(riskScenario.analysis_price)}</span>
            </div>
          </div>
        </>
      ) : (
        <AvailableRiskScenario riskScenario={riskScenario} />
      )}

      <div className="vs-disclosure">{RISK_SCENARIO_DISCLOSURE}</div>
    </section>
  );
}

function AvailableRiskScenario({ riskScenario }: { riskScenario: RiskScenario }) {
  const decision = riskScenario.decision;

  return (
    <div>
      <div className="vs-grid" style={{ marginBottom: 14 }}>
        <div className="vs-stat">
          <span className="vs-stat__label">Harga Analisis</span>
          <span className="vs-stat__value">{formatDecimalOrDash(riskScenario.analysis_price)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Reference Entry</span>
          <span className="vs-stat__value">{formatDecimalOrDash(riskScenario.reference_entry)}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Sumber Entry</span>
          <span className="vs-stat__value">{riskScenario.entry_source ?? "—"}</span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Waktu Entry (entry_as_of)</span>
          <span className="vs-stat__value">{formatUtcTimestamp(riskScenario.entry_as_of)}</span>
        </div>
      </div>

      {decision && (
        <>
          <div className="vs-grid" style={{ marginBottom: 14 }}>
            <div className="vs-stat">
              <span className="vs-stat__label">Kandidat Arah</span>
              <span className="vs-badge" data-direction={decision.candidate_direction}>
                {DIRECTION_LABEL[decision.candidate_direction]}
              </span>
            </div>
            <div className="vs-stat">
              <span className="vs-stat__label">Arah Final</span>
              <span className="vs-badge" data-direction={decision.direction}>
                {DIRECTION_LABEL[decision.direction]}
              </span>
            </div>
            <div className="vs-stat">
              <span className="vs-stat__label">Gaya Trading</span>
              <span className="vs-stat__value">{decision.style}</span>
            </div>
            <div className="vs-stat">
              <span className="vs-stat__label">Stop</span>
              <span className="vs-stat__value">{formatDecimalOrDash(decision.stop)}</span>
            </div>
            <div className="vs-stat">
              <span className="vs-stat__label">Jarak Risiko</span>
              <span className="vs-stat__value">{formatDecimalOrDash(decision.risk_distance)}</span>
            </div>
            <div className="vs-stat">
              <span className="vs-stat__label">Referensi Struktur</span>
              <span className="vs-stat__value">{formatDecimalOrDash(decision.structure_reference)}</span>
            </div>
            <div className="vs-stat">
              <span className="vs-stat__label">Horizon (bar)</span>
              <span className="vs-stat__value">{decision.horizon_bars ?? "—"}</span>
            </div>
            <div className="vs-stat">
              <span className="vs-stat__label">Berlaku Hingga</span>
              <span className="vs-stat__value">{formatUtcTimestamp(decision.expires_at)}</span>
            </div>
          </div>

          {decision.direction === "NO_TRADE" && (
            <div className="vs-notice" role="status" style={{ marginBottom: 14 }}>
              Evaluasi risiko tersedia, namun arah final adalah NO_TRADE — tidak ada rencana
              entry yang dibuat untuk kondisi pasar saat ini.
            </div>
          )}

          {decision.targets.length > 0 && (
            <>
              <h3 style={{ fontSize: 14, marginBottom: 8 }}>Target</h3>
              <ul className="vs-list" style={{ marginBottom: 14 }}>
                {decision.targets.map((target) => (
                  <li key={target.level} className="vs-notice">
                    TP{target.level} — {target.rr}R · {formatDecimalOrDash(target.price)}
                  </li>
                ))}
              </ul>
            </>
          )}

          {decision.risk_reasons.length > 0 && (
            <>
              <h3 style={{ fontSize: 14, marginBottom: 8 }}>Alasan Risiko</h3>
              <ul className="vs-list">
                {decision.risk_reasons.map((code) => (
                  <li key={code} className="vs-notice">
                    {riskReasonCopy(code)}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </div>
  );
}
