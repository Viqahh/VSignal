import type { RiskScenario } from "../../lib/contracts/analysis";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { DIRECTION_LABEL, riskReasonCopy } from "../../lib/product/copy";
import { RISK_SCENARIO_DISCLOSURE } from "../../lib/product/disclosures";
import { DefinitionRow, Metric } from "../ui/Stat";

/**
 * Accepted v1 risk scenario.
 *
 * D143 brings this card to the same risk language as `/signal-ai` without
 * merging the two contracts — this stays the v1 artifact, with v1 field
 * names and v1 semantics.
 *
 * Deliberate invariants:
 * - Entry is the authoritative `riskScenario.reference_entry`. The candle
 *   close (`analysis_price`) is diagnostic context and is NEVER promoted
 *   into Entry; when no reference entry exists, no Entry is shown at all.
 * - Exactly one Take Profit is displayed, from the contract's `level === 1`
 *   target. TP2/TP3 stay in the contract (and in saved history artifacts)
 *   and are not surfaced as user-facing targets.
 * - A candidate direction is not a trade. When the final direction is
 *   `NO_TRADE` the primary trio is withheld and the levels are shown as
 *   quiet diagnostics, so the card cannot read as an actionable plan.
 */
export function RiskScenarioCard({
  riskScenario,
}: {
  riskScenario: RiskScenario;
}) {
  return (
    <section className="vs-card" aria-labelledby="risk-scenario-heading">
      <h2 id="risk-scenario-heading" className="vs-card__title">
        Trade Decision &amp; Risk
      </h2>

      {riskScenario.status === "UNAVAILABLE_NO_REFERENCE_ENTRY" ? (
        <div data-testid="risk-no-reference-entry">
          <div className="vs-notice vs-notice--warning" role="status">
            Skenario risiko belum tersedia karena reference entry pasar yang
            memenuhi kontrak belum tersedia.
          </div>
          <div className="vs-defs" style={{ marginTop: "var(--s3)" }}>
            <DefinitionRow
              label="Harga analisis (diagnostik)"
              value={formatDecimalOrDash(riskScenario.analysis_price)}
            />
          </div>
        </div>
      ) : (
        <AvailableRiskScenario riskScenario={riskScenario} />
      )}

      <div className="vs-disclosure">{RISK_SCENARIO_DISCLOSURE}</div>
    </section>
  );
}

function AvailableRiskScenario({
  riskScenario,
}: {
  riskScenario: RiskScenario;
}) {
  const decision = riskScenario.decision;
  // The accepted contract's first target. Never recomputed, averaged, or
  // replaced by a higher level when absent.
  const firstTarget =
    decision?.targets.find((target) => target.level === 1) ?? null;
  const setupUsable = decision !== null && decision.direction !== "NO_TRADE";

  return (
    <div data-testid="risk-scenario-available">
      {decision && (
        <div className="vs-setup">
          <span className="vs-setup__group">
            <span className="vs-setup__label">Final Trade Decision</span>
            <span
              className="vs-badge"
              data-direction={decision.candidate_direction}
              data-testid="risk-candidate-direction"
            >
              {DIRECTION_LABEL[decision.candidate_direction]}
            </span>
          </span>
          <span className="vs-setup__group">
            <span className="vs-setup__label">Trade Setup</span>
            <span
              className="vs-setup__value"
              data-usable={setupUsable}
              data-testid="risk-setup-usability"
            >
              {setupUsable ? "Dapat digunakan" : "Tidak dapat digunakan"}
            </span>
          </span>
        </div>
      )}

      {decision && setupUsable && (
        <div className="vs-metrics" data-testid="risk-primary-metrics">
          <Metric
            label="Entry"
            role="entry"
            value={formatDecimalOrDash(riskScenario.reference_entry)}
            testId="risk-entry-value"
          />
          <Metric
            label="Stop Loss (SL)"
            role="stop"
            value={formatDecimalOrDash(decision.stop)}
            testId="risk-stop-value"
          />
          <Metric
            label="Take Profit (TP)"
            role="target"
            value={firstTarget ? formatDecimalOrDash(firstTarget.price) : "—"}
            note={firstTarget ? `${firstTarget.rr}R` : undefined}
            testId="risk-target-value"
          />
        </div>
      )}

      {decision && !setupUsable && (
        <div data-testid="risk-diagnostic-values">
          <div className="vs-notice" role="status">
            Arah final adalah NO_TRADE — tidak ada rencana entry yang dibuat
            untuk kondisi pasar saat ini. Angka di bawah bersifat diagnostik,
            bukan rekomendasi entry.
          </div>
          <div className="vs-defs" style={{ marginTop: "var(--s3)" }}>
            <DefinitionRow
              label="Entry (diagnostik)"
              value={formatDecimalOrDash(riskScenario.reference_entry)}
            />
            <DefinitionRow
              label="Stop Loss (diagnostik)"
              value={formatDecimalOrDash(decision.stop)}
            />
            <DefinitionRow
              label="Take Profit (TP)"
              value={
                <span data-testid="risk-target-value">
                  {firstTarget ? formatDecimalOrDash(firstTarget.price) : "—"}
                </span>
              }
            />
          </div>
        </div>
      )}

      {/* Supporting detail: available, and visibly not the decision. */}
      <div className="vs-defs" style={{ marginTop: "var(--s3)" }}>
        <DefinitionRow
          label="Harga analisis"
          value={
            <span data-testid="risk-analysis-price">
              {formatDecimalOrDash(riskScenario.analysis_price)}
            </span>
          }
        />
        <DefinitionRow
          label="Sumber entry"
          value={riskScenario.entry_source ?? "—"}
        />
        <DefinitionRow
          label="Waktu entry"
          value={formatUtcTimestamp(riskScenario.entry_as_of)}
        />
        {decision && (
          <>
            <DefinitionRow
              label="Arah final"
              value={
                <span data-testid="risk-final-direction">
                  {DIRECTION_LABEL[decision.direction]}
                </span>
              }
            />
            <DefinitionRow label="Gaya trading" value={decision.style} />
            <DefinitionRow
              label="Jarak risiko"
              value={formatDecimalOrDash(decision.risk_distance)}
            />
            <DefinitionRow
              label="Referensi struktur"
              value={formatDecimalOrDash(decision.structure_reference)}
            />
            <DefinitionRow
              label="Horizon (bar)"
              value={decision.horizon_bars ?? "—"}
            />
            <DefinitionRow
              label="Berlaku hingga"
              value={formatUtcTimestamp(decision.expires_at)}
            />
          </>
        )}
      </div>

      {decision && decision.risk_reasons.length > 0 && (
        <>
          <h3 className="vs-subheading">Alasan Risiko</h3>
          <ul className="vs-list" data-testid="risk-reasons">
            {decision.risk_reasons.map((code) => (
              <li key={code}>{riskReasonCopy(code)}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
