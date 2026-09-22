"use client";

import { Notice } from "../ui/Notice";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import {
  autoSelectionReasonCopy,
  newsStateCopy,
  qualityNoteCopy,
  riskReasonCopy,
  riskScenarioV3StatusCopy,
} from "../../lib/product/copy";
import { SIGNAL_STRENGTH_DISCLOSURE } from "../../lib/product/disclosures";
import {
  STRATEGY_FAMILY_LABEL,
  SYMBOL_DISPLAY_LABEL,
  TRADING_STYLE_LABEL,
  type StrategyFamily,
  type TradingStyle,
} from "../../lib/product/v3Constants";
import type { DecisionSupportAnalysisV3 } from "../../lib/contracts/analysisV3";

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="vs-stat">
      <span className="vs-stat__label">{label}</span>
      <span className="vs-stat__value">{value}</span>
    </div>
  );
}

function familyLabel(value: string): string {
  return STRATEGY_FAMILY_LABEL[value as StrategyFamily] ?? value;
}

/**
 * Renders one accepted `DecisionSupportAnalysisV3` for supervised
 * functional testing.
 *
 * Deliberate invariants:
 * - `NO_TRADE` is shown as `NO_TRADE`, never relabeled "HOLD".
 * - Signal Strength is rendered only when non-null; `NEWS` is scoreless
 *   by accepted contract, and a null score/strength is shown as an
 *   explicit "tidak berlaku" state, never as `0`.
 * - Provider news sentiment is never displayed, and NEWS evidence is
 *   never presented as the trade direction.
 * - An unavailable risk scenario shows its actual stable status, never a
 *   fabricated entry derived from the candle close.
 */
export function SignalAiResultView({ analysis }: { analysis: DecisionSupportAnalysisV3 }) {
  const { market_overview: overview, strategy_analysis: strategy, risk_scenario: risk } = analysis;
  const decision = strategy.decision;
  const audit = strategy.routing_audit;
  const wasAuto = analysis.requested_strategy_family === "AUTO";
  // Provider availability for a MANUAL NEWS request. The v3 artifact only
  // carries an explicit `news_status` inside `routing_audit`, which exists
  // for AUTO requests alone -- so for a manual request it must be derived
  // from `strategy_analysis.status`, NOT from the presence of
  // `news_evidence`. A configured, healthy provider legitimately returns no
  // evidence (e.g. `NO_FRESH_RELEVANT_NEWS`: the fetch succeeded, no fresh
  // relevant event existed), and by the accepted A9C contract the engine
  // cannot report an AVAILABLE NEWS strategy analysis without a successful
  // provider fetch. Inferring "UNAVAILABLE" from missing evidence therefore
  // reported a working provider as down.
  const newsProviderStatus = strategy.status === "AVAILABLE" ? "AVAILABLE" : "UNAVAILABLE";

  const newsRelevant =
    wasAuto ||
    analysis.requested_strategy_family === "NEWS" ||
    analysis.selected_strategy_family === "NEWS";

  return (
    <div>
      {/* A. Market */}
      <section className="vs-card" aria-labelledby="v3-market-heading">
        <h2 id="v3-market-heading" className="vs-card__title">
          Market
        </h2>
        <div className="vs-grid">
          <Stat label="Simbol" value={SYMBOL_DISPLAY_LABEL[overview.symbol] ?? overview.symbol} />
          <Stat label="Timeframe" value={overview.timeframe} />
          <Stat
            label="Trading Style"
            value={
              TRADING_STYLE_LABEL[analysis.trading_style as TradingStyle] ?? analysis.trading_style
            }
          />
          <Stat
            label="Harga penutupan candle"
            value={formatDecimalOrDash(overview.latest_closed_candle.close)}
          />
          <Stat
            label="Candle analisis (open time)"
            value={formatUtcTimestamp(overview.latest_closed_candle.open_time)}
          />
          <Stat label="Data pasar per" value={formatUtcTimestamp(overview.market_data_as_of)} />
          <Stat label="Sumber data pasar" value={overview.market_data_provider} />
        </div>
      </section>

      {/* B. Strategy */}
      <section className="vs-card" aria-labelledby="v3-strategy-heading">
        <h2 id="v3-strategy-heading" className="vs-card__title">
          Strategy
        </h2>
        <div className="vs-grid">
          <Stat
            label="Strategy diminta"
            value={<span data-testid="requested-family">{familyLabel(analysis.requested_strategy_family)}</span>}
          />
          <Stat
            label="Strategy dijalankan"
            value={<span data-testid="selected-family">{familyLabel(analysis.selected_strategy_family)}</span>}
          />
          <Stat label="Versi strategy" value={analysis.versions.strategy_version} />
          <Stat label="Versi kontrak analisis" value={analysis.versions.contract_version} />
          <Stat label="Versi risk" value={analysis.versions.risk_version} />
        </div>

        {wasAuto && audit && (
          <>
            <p data-testid="auto-selected-line" style={{ marginTop: 14, marginBottom: 10 }}>
              <strong>Auto selected: {familyLabel(analysis.selected_strategy_family)}</strong>
            </p>
            <div className="vs-grid">
              <Stat
                label="Alasan pemilihan"
                value={autoSelectionReasonCopy(audit.selection_reason)}
              />
              <Stat label="Versi router" value={audit.router_version} />
              <Stat label="Status berita saat routing" value={audit.news_status} />
              {audit.news_degradation_reason && (
                <Stat
                  label="Keterbatasan penyedia berita"
                  value={newsStateCopy(audit.news_degradation_reason)}
                />
              )}
            </div>
          </>
        )}
      </section>

      {/* C. Signal */}
      <section className="vs-card" aria-labelledby="v3-signal-heading">
        <h2 id="v3-signal-heading" className="vs-card__title">
          Signal
        </h2>

        {strategy.status === "AVAILABLE" && decision ? (
          <>
            <p style={{ margin: "0 0 12px" }}>
              <span className="vs-badge" data-direction={decision.direction} data-testid="signal-direction">
                {decision.direction}
              </span>
            </p>

            <div className="vs-grid">
              {decision.signal_strength !== null ? (
                <Stat
                  label="Signal Strength"
                  value={
                    <span data-testid="signal-strength">{decision.signal_strength} / 100</span>
                  }
                />
              ) : (
                <Stat
                  label="Signal Strength"
                  value={
                    <span data-testid="signal-strength-not-applicable">
                      {decision.strategy_family === "NEWS"
                        ? "Tidak berlaku — strategi NEWS tidak memakai skor."
                        : "Tidak tersedia untuk hasil ini."}
                    </span>
                  }
                />
              )}

              {decision.strategy_score !== null && decision.max_abs_strategy_score !== null && (
                <Stat
                  label="Skor strategi"
                  value={`${decision.strategy_score} (skala ±${decision.max_abs_strategy_score})`}
                />
              )}
            </div>

            <p className="vs-disclosure" data-testid="signal-strength-disclosure" style={{ marginTop: 12 }}>
              {SIGNAL_STRENGTH_DISCLOSURE}
            </p>

            {decision.quality_reasons.length > 0 && (
              <ul className="vs-list" style={{ marginTop: 12 }}>
                {decision.quality_reasons.map((code) => (
                  <li key={code}>{qualityNoteCopy(code)}</li>
                ))}
              </ul>
            )}
          </>
        ) : (
          <div data-testid="strategy-unavailable">
            <Notice tone="warning">
              Analisis strategi tidak tersedia untuk permintaan ini
              {strategy.unavailable_reason
                ? `: ${newsStateCopy(strategy.unavailable_reason)}`
                : "."}
            </Notice>
          </div>
        )}
      </section>

      {/* D. Risk Scenario */}
      <section className="vs-card" aria-labelledby="v3-risk-heading">
        <h2 id="v3-risk-heading" className="vs-card__title">
          Skenario Risiko
        </h2>

        {risk.status === "AVAILABLE" && risk.decision ? (
          <div className="vs-grid" data-testid="risk-available">
            <Stat label="Entry (acuan otoritatif)" value={formatDecimalOrDash(risk.reference_entry)} />
            <Stat label="Sumber entry" value={risk.entry_source ?? "—"} />
            <Stat label="Entry per" value={formatUtcTimestamp(risk.entry_as_of)} />
            <Stat label="Stop Loss" value={formatDecimalOrDash(risk.decision.stop)} />
            {[1, 2, 3].map((level) => {
              const target = risk.decision?.targets.find((item) => item.level === level);
              return (
                <Stat
                  key={level}
                  label={`TP${level}`}
                  value={target ? `${formatDecimalOrDash(target.price)} (${target.rr}R)` : "—"}
                />
              );
            })}
            <Stat label="Kedaluwarsa" value={formatUtcTimestamp(risk.decision.expires_at)} />
            <Stat label="Arah rencana risiko" value={risk.decision.direction} />
          </div>
        ) : (
          <div data-testid="risk-unavailable">
            <Notice tone="warning">{riskScenarioV3StatusCopy(risk.status)}</Notice>
          </div>
        )}

        {risk.decision && risk.decision.risk_reasons.length > 0 && (
          <ul className="vs-list" style={{ marginTop: 12 }}>
            {risk.decision.risk_reasons.map((code) => (
              <li key={code}>{riskReasonCopy(code)}</li>
            ))}
          </ul>
        )}
      </section>

      {/* E. NEWS */}
      {newsRelevant && (
        <section className="vs-card" aria-labelledby="v3-news-heading">
          <h2 id="v3-news-heading" className="vs-card__title">
            Berita (NEWS)
          </h2>
          <div className="vs-grid">
            <Stat
              label="Status penyedia berita"
              value={
                <span data-testid="news-status">
                  {audit ? audit.news_status : newsProviderStatus}
                </span>
              }
            />
            {audit?.news_degradation_reason && (
              <Stat label="Keterbatasan" value={newsStateCopy(audit.news_degradation_reason)} />
            )}
            {strategy.status === "UNAVAILABLE" && strategy.unavailable_reason && (
              <Stat label="Keterbatasan" value={newsStateCopy(strategy.unavailable_reason)} />
            )}
          </div>

          {strategy.news_evidence ? (
            <div className="vs-grid" style={{ marginTop: 12 }}>
              <Stat label="Sumber berita" value={strategy.news_evidence.event.source} />
              <Stat label="Judul" value={strategy.news_evidence.event.title} />
              <Stat
                label="Dipublikasikan"
                value={formatUtcTimestamp(strategy.news_evidence.event.published_at)}
              />
              <Stat
                label="Candle konfirmasi reaksi"
                value={formatUtcTimestamp(strategy.news_evidence.reaction_anchor_close_time)}
              />
            </div>
          ) : (
            <p style={{ marginTop: 12, marginBottom: 0 }}>
              Tidak ada bukti berita yang dipakai untuk hasil ini.
            </p>
          )}

          <p className="vs-disclosure" style={{ marginTop: 12 }}>
            Arah signal ditentukan dari reaksi pasar setelah publikasi, bukan dari
            sentimen penyedia berita.
          </p>
        </section>
      )}
    </div>
  );
}
