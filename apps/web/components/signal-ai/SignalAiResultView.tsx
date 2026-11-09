"use client";

import { DecisionHeader } from "../ui/DecisionHeader";
import { Notice } from "../ui/Notice";
import { StateCard } from "../ui/StateCard";
import { DefinitionRow, Metric, Stat } from "../ui/Stat";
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
import type { PublicExplanationResult } from "../../lib/contracts/explanation";
import { ExplanationResultView } from "../analysis/ExplanationPanel";
import { WhySignal, type EvidenceItem } from "../analysis/WhySignal";
import { classifyNewsCheck } from "../../lib/product/newsStatus";
import { Skeleton } from "../ui/Skeleton";
import { Button } from "../ui/Button";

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
 *   explicit "not applicable" state, never as `0`.
 * - Provider news sentiment is never displayed, and NEWS evidence is
 *   never presented as the trade direction.
 * - An unavailable risk scenario shows its actual stable status, never a
 *   fabricated entry derived from the candle close.
 * - D141: a strategy's directional bias and an actionable trade setup are
 *   presented as two different things. Entry/SL/TP are shown as primary
 *   values ONLY when the risk engine produced a usable directional plan;
 *   a rejected plan keeps its diagnostic numbers, quietly, so the page can
 *   never read as "BUY @ entry, SL, TP" when risk said no.
 * - D141: exactly one Take Profit is displayed, taken from the accepted
 *   contract's `level === 1` target. TP2/TP3 remain in the contract and
 *   are deliberately not surfaced here.
 */
export function SignalAiResultView({
  analysis,
  mode = "advanced",
  explanation = null,
  explanationState = "success",
  onRetryExplanation,
}: {
  analysis: DecisionSupportAnalysisV3;
  mode?: "quick" | "advanced";
  explanation?: PublicExplanationResult | null;
  explanationState?: "idle" | "loading" | "success" | "error";
  onRetryExplanation?: () => void;
}) {
  const {
    market_overview: overview,
    strategy_analysis: strategy,
    risk_scenario: risk,
  } = analysis;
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
  const newsProviderStatus =
    strategy.status === "AVAILABLE" ? "AVAILABLE" : "UNAVAILABLE";

  // A manual technical strategy never consults news, so a News card on
  // that result is pure noise -- and an empty one invites the reader to
  // assume a check happened. Only AUTO (which really does consult the
  // provider while routing) and NEWS itself get the card.
  const isNewsStrategy =
    analysis.requested_strategy_family === "NEWS" ||
    analysis.selected_strategy_family === "NEWS";
  const showNewsCard = wasAuto || isNewsStrategy;

  const riskDecision = risk.status === "AVAILABLE" ? risk.decision : null;
  // The accepted contract's first target. Never averaged, never the
  // highest, never recomputed -- and never substituted when absent.
  const firstTarget =
    riskDecision?.targets.find((target) => target.level === 1) ?? null;
  // A directional risk plan is the only thing that may be presented as a
  // usable setup. `NO_TRADE` here means the risk engine rejected the plan.
  // P0 guard. The engine can only publish a risk direction equal to the
  // strategy direction or NO_TRADE (`app/multi_strategy/risk.py`), so a
  // directional risk plan that disagrees with the strategy is a broken
  // artifact, not a trade. Presenting it as an actionable setup would
  // show "Final Trade Decision BUY" beside a SELL technical direction and
  // let the reader act on the contradiction. The UI refuses to resolve
  // it: no levels are shown and the disagreement is stated.
  const directionsDisagree =
    riskDecision !== null &&
    decision != null &&
    riskDecision.direction !== "NO_TRADE" &&
    riskDecision.direction !== decision.direction;
  const setupUsable =
    riskDecision !== null &&
    riskDecision.direction !== "NO_TRADE" &&
    !directionsDisagree;
  // Market Bias is the sign of the strategy score, exactly as the
  // cross-asset view derives it, so the two surfaces never disagree on
  // the same underlying evidence. A scoreless strategy (NEWS) has no
  // bias to state and says so rather than showing a fabricated NEUTRAL.
  const score = decision?.strategy_score ?? null;
  const marketBias =
    score === null
      ? "Unavailable"
      : score > 0
        ? "BULLISH"
        : score < 0
          ? "BEARISH"
          : "NEUTRAL";
  // NEWS carries no technical score at all by accepted contract, so no
  // copy on this surface may imply one was computed or compared.
  const isNews = decision?.strategy_family === "NEWS";
  // The three heaviest contributions, ranked by magnitude rather than by
  // the order the contract happens to list them -- a signed score of -3
  // is stronger evidence than one of +1. `sort` is stable, so ties keep
  // contract order and the line stays deterministic. No score is
  // changed, recomputed or summed.
  // Every scored rule, heaviest first. `sort` is stable, so ties keep
  // contract order and the list stays deterministic. No score is changed,
  // recomputed or summed.
  const evidenceItems: EvidenceItem[] = decision
    ? [...decision.contributions]
        .sort((a, b) => Math.abs(b.score) - Math.abs(a.score))
        .map((item) => ({ id: item.rule_id, score: item.score }))
    : [];
  // One short sentence for why the final decision is what it is. The
  // most specific available cause wins, so a risk veto is never hidden
  // behind a generic summary.
  const decisionReason =
    strategy.status === "UNAVAILABLE"
      ? newsStateCopy(strategy.unavailable_reason ?? "STRATEGY_UNAVAILABLE")
      : riskDecision?.risk_reasons[0]
        ? riskReasonCopy(riskDecision.risk_reasons[0])
        : decision?.quality_reasons[0]
          ? qualityNoteCopy(decision.quality_reasons[0])
          : risk.status !== "AVAILABLE"
            ? riskScenarioV3StatusCopy(risk.status)
            : setupUsable
              ? isNews
                ? "The NEWS strategy produced a direction and the risk plan is valid."
                : "The strategy threshold was met and the risk plan is valid."
              : "No trade setup passed the strategy and risk rules.";

  // The decision the page concludes with, restated at the top. Taken from
  // the same `riskDecision` the risk card renders -- never recomputed, and
  // never substituted when the risk engine produced nothing.
  // An inconsistent artifact has no final decision to announce, so the
  // header says so rather than picking one of the two disagreeing sides.
  const finalDecision =
    riskDecision && !directionsDisagree ? riskDecision.direction : null;

  return (
    <div className="vs-stack">
      <DecisionHeader
        testIdPrefix="v3-decision-header"
        symbol={SYMBOL_DISPLAY_LABEL[overview.symbol] ?? overview.symbol}
        decision={finalDecision}
        meta={[
          overview.timeframe,
          TRADING_STYLE_LABEL[analysis.trading_style as TradingStyle] ??
            analysis.trading_style,
          familyLabel(analysis.selected_strategy_family),
        ]}
        freshnessLabel="Market Data As Of"
        freshness={formatUtcTimestamp(overview.market_data_as_of)}
      />

      {/* D. Risk scenario */}
      <section className="vs-card" aria-labelledby="v3-risk-heading">
        <h2 id="v3-risk-heading" className="vs-card__title">
          Final Trade Decision &amp; Risk
        </h2>

        {riskDecision ? (
          <div data-testid="risk-available">
            {/* Bias and setup are two different claims (§18). */}
            <div className="vs-setup">
              <span className="vs-setup__group">
                <span className="vs-setup__label">Final Trade Decision</span>
                <span
                  className="vs-badge"
                  data-direction={riskDecision.direction}
                  data-testid="risk-direction"
                >
                  {riskDecision.direction}
                </span>
              </span>
              <span className="vs-setup__group">
                <span className="vs-setup__label">Trade Setup</span>
                <span
                  className="vs-setup__value"
                  data-usable={setupUsable}
                  data-testid="risk-setup-usability"
                >
                  {setupUsable ? "Actionable" : "Not Actionable"}
                </span>
              </span>
            </div>

            {setupUsable ? (
              <div className="vs-metrics" data-testid="risk-primary-metrics">
                <Metric
                  label="Entry"
                  role="entry"
                  value={formatDecimalOrDash(risk.reference_entry)}
                  testId="risk-entry-value"
                />
                <Metric
                  label="Stop Loss (SL)"
                  role="stop"
                  value={formatDecimalOrDash(riskDecision.stop)}
                  testId="risk-stop-value"
                />
                <Metric
                  label="Take Profit (TP)"
                  role="target"
                  value={
                    firstTarget ? formatDecimalOrDash(firstTarget.price) : "—"
                  }
                  testId="risk-target-value"
                />
                {/*
                  Risk/Reward is the contract's own `rr` on the accepted
                  target -- never computed here from entry/stop/target, so
                  the page cannot publish a ratio the risk engine did not.
                */}
                <Metric
                  label="Risk / Reward"
                  value={firstTarget ? `1 : ${firstTarget.rr}` : "—"}
                  testId="risk-rr-value"
                />
              </div>
            ) : (
              <>
                <Notice tone="warning">
                  {directionsDisagree ? (
                    <span data-testid="direction-conflict">
                      This result is inconsistent: the strategy direction is{" "}
                      {decision?.direction} while the risk plan is{" "}
                      {riskDecision.direction}. No trade setup is shown,
                      because the two cannot both be acted on.
                    </span>
                  ) : (
                    "The risk plan did not produce an actionable setup. The values below are diagnostic, not an entry recommendation."
                  )}
                </Notice>
                {/*
                  The same three named levels the actionable branch shows,
                  held at an em dash. A rejected plan must not leave the
                  reader looking for an Entry/SL/TP that is simply absent,
                  and it must not present the diagnostic numbers below as
                  if they were those levels.
                */}
                <div className="vs-metrics" data-testid="risk-levels-unavailable">
                  <Metric label="Entry" value="—" />
                  <Metric label="Stop Loss (SL)" value="—" />
                  <Metric label="Take Profit (TP)" value="—" />
                </div>
                {mode === "advanced" && (
                <div className="vs-defs" data-testid="risk-diagnostic-values">
                  <DefinitionRow
                    label="Entry (Diagnostic)"
                    value={formatDecimalOrDash(risk.reference_entry)}
                  />
                  <DefinitionRow
                    label="Stop Loss (Diagnostic)"
                    value={formatDecimalOrDash(riskDecision.stop)}
                  />
                  <DefinitionRow
                    label="Take Profit (TP)"
                    value={
                      <span data-testid="risk-target-value">
                        {firstTarget
                          ? formatDecimalOrDash(firstTarget.price)
                          : "—"}
                      </span>
                    }
                  />
                </div>
                )}
              </>
            )}

            <div className="vs-defs" style={{ marginTop: "var(--s3)" }}>
              <DefinitionRow
                label="Entry Source"
                value={risk.entry_source ?? "—"}
              />
              <DefinitionRow
                label="Entry Time"
                value={formatUtcTimestamp(risk.entry_as_of)}
              />
              <DefinitionRow
                label="Expires At"
                value={formatUtcTimestamp(riskDecision.expires_at)}
              />
            </div>
          </div>
        ) : (
          <div data-testid="risk-unavailable">
            <div className="vs-setup">
              <span className="vs-setup__group">
                <span className="vs-setup__label">Final Trade Decision</span>
                <span className="vs-setup__value">Unavailable</span>
              </span>
            </div>
            <StateCard
              tone="warning"
              title="Risk scenario unavailable"
              body={riskScenarioV3StatusCopy(risk.status)}
            />
            <div className="vs-metrics" data-testid="risk-levels-unavailable">
              <Metric label="Entry" value="—" />
              <Metric label="Stop Loss (SL)" value="—" />
              <Metric label="Take Profit (TP)" value="—" />
            </div>
          </div>
        )}

        {/*
          Why the final decision is what it is, in one sentence. Omitted
          when the risk engine published its own reason codes below, so
          the same cause is never stated twice.
        */}
        {(!riskDecision || riskDecision.risk_reasons.length === 0) && (
          <p className="vs-disclosure" data-testid="decision-reason">
            Decision reason: {decisionReason}
          </p>
        )}

        {risk.decision && risk.decision.risk_reasons.length > 0 && (
          <ul
            className="vs-list"
            data-testid="risk-reasons"
            style={{ marginTop: "var(--s3)" }}
          >
            {risk.decision.risk_reasons.map((code) => (
              <li key={code}>{riskReasonCopy(code)}</li>
            ))}
          </ul>
        )}
      </section>

      {/*
        Why This Signal? -- the same `contributions` the contract carries,
        presented for a reader who does not know the rule vocabulary.
        Raw rule IDs and quality notes stay under Advanced Details.
      */}
      <WhySignal
        headingId="v3-evidence-heading"
        testId="why-signal"
        /*
          The decision whose evidence this is, so the card can say which
          sign supports it. A NO_TRADE anywhere in the chain -- strategy
          or risk -- means nothing is supported.
        */
        outcome={
          riskDecision?.direction === "NO_TRADE" ||
          decision == null ||
          decision.direction === "NO_TRADE"
            ? "NO_TRADE"
            : decision.direction
        }
        items={evidenceItems}
        emptyNote={
          isNews
            ? strategy.news_evidence
              ? "Not applicable — the NEWS strategy has no technical rule contributions. Its evidence is the news event shown under News Context."
              : "Not applicable — the NEWS strategy has no technical rule contributions, and no news event evidence was recorded for this result."
            : "No scored rule contributions are available for this result."
        }
        advanced={
          decision
            ? decision.quality_reasons
                .filter((code) => qualityNoteCopy(code) !== decisionReason)
                .map((code) => qualityNoteCopy(code))
            : []
        }
      />

      {/*
        E. NEWS. Rendered only when news was actually part of this result:
        AUTO consults the provider while routing, and NEWS is built on it.
        A manual technical strategy never consults news, so no card is
        shown at all rather than an empty one that implies a check.

        "Checked, nothing relevant" and "the provider could not be reached"
        are different facts and are never rendered alike.
      */}
      {showNewsCard && (
        <section className="vs-card" aria-labelledby="v3-news-heading">
          <h2 id="v3-news-heading" className="vs-card__title">
            News Context
          </h2>

          {(() => {
            const reason =
              audit?.news_degradation_reason ??
              (strategy.status === "UNAVAILABLE"
                ? strategy.unavailable_reason
                : null);
            const check = classifyNewsCheck({
              routingStatus: audit ? audit.news_status : newsProviderStatus,
              degradationReason: reason,
              /*
                The NEWS decision, not the evidence, says whether a
                direction was confirmed: `evaluate_news` attaches an event
                on three separate NO_TRADE paths.

                And only a NEWS decision may answer that. Under AUTO the
                decision on screen is whichever family the router picked,
                so passing it here let a BREAKOUT BUY stand in as NEWS
                confirmation for an event the NEWS evaluation had in fact
                left unconfirmed. A technical decision says nothing about
                news; withholding it leaves the event correctly
                unconfirmed, or CHECK_UNRECORDED when nothing was
                recorded at all.
              */
              decisionDirection: isNews ? decision.direction : null,
              qualityReasons: isNews ? decision.quality_reasons : [],
              hasEvent: strategy.news_evidence != null,
              hasMeasuredReaction:
                strategy.news_evidence?.news_reaction_return != null,
            });
            return (
              <>
                <p
                  className="vs-news-line"
                  data-tone={check.tone}
                  data-testid="news-check-line"
                >
                  <span className="vs-news-line__state" data-testid="news-check-state">
                    {check.state}
                  </span>
                  {reason && (
                    <span className="vs-news-line__detail">
                      {newsStateCopy(reason)}
                    </span>
                  )}
                </p>

                {strategy.news_evidence ? (
                  <div className="vs-defs" style={{ marginTop: "var(--s3)" }}>
                    <DefinitionRow
                      label="Headline"
                      value={strategy.news_evidence.event.title}
                    />
                    <DefinitionRow
                      label="Source"
                      value={strategy.news_evidence.event.source}
                    />
                    <DefinitionRow
                      label="Published At"
                      value={formatUtcTimestamp(
                        strategy.news_evidence.event.published_at,
                      )}
                    />
                    {/*
                      `reaction_anchor_close_time` is the last candle that
                      closed BEFORE the event (`_find_reaction_anchor`
                      takes `close_time <= published_at`), i.e. the price
                      the reaction is measured FROM. "Reaction Confirmation
                      Candle" read as if it were a timestamp confirming the
                      reaction, which the contract never carries.
                    */}
                    <DefinitionRow
                      label="Pre-Event Reference Candle"
                      value={formatUtcTimestamp(
                        strategy.news_evidence.reaction_anchor_close_time,
                      )}
                    />
                  </div>
                ) : (
                  /*
                    No headline is ever invented. When the strategy is NEWS
                    and no event was recorded, that absence is stated
                    plainly. AUTO normally needs nothing further -- except
                    when the artifact does not record what the check found,
                    where a bare "Checked" would invite the reader to
                    assume it found nothing.
                  */
                  (isNewsStrategy || check.kind === "CHECK_UNRECORDED") && (
                    <p
                      style={{ marginTop: "var(--s3)", marginBottom: 0 }}
                      data-testid="news-no-evidence"
                    >
                      {check.kind === "NOT_CONFIGURED"
                        ? "The news provider is not set up on this server, so no news check was attempted. This is a configuration state, not a finding about the market."
                        : check.kind === "FETCH_FAILED"
                          ? "The news check was attempted but could not complete, so no event is shown. This is not the same as finding no relevant news."
                          : check.kind === "EVENT_UNCONFIRMED"
                            ? "A news event was found, but the market reaction could not confirm a direction."
                            : check.kind === "CHECK_UNRECORDED"
                              ? "A news check ran for this request. This result does not record what it found, so nothing more is claimed here."
                              : "The provider was checked and no event met the freshness and relevance rules."}
                    </p>
                  )
                )}

                {/* Provider diagnostics are secondary -- advanced only. */}
                {mode === "advanced" && (
                  <details className="vs-advanced" data-testid="news-advanced">
                    <summary className="vs-advanced__summary">
                      Advanced Details
                    </summary>
                    <div className="vs-advanced__body">
                      <div className="vs-defs">
                        <DefinitionRow
                          label="News Provider Status"
                          value={
                            <span data-testid="news-status">
                              {audit ? audit.news_status : newsProviderStatus}
                            </span>
                          }
                        />
                        {reason && (
                          <DefinitionRow
                            label="Limitations"
                            value={newsStateCopy(reason)}
                          />
                        )}
                      </div>
                    </div>
                  </details>
                )}

                {/*
                  Only meaningful once an event actually informed a
                  direction. With nothing checked there is no direction to
                  qualify, and the sentence just adds noise to a failure.
                */}
                {isNewsStrategy && strategy.news_evidence && (
                  <p className="vs-disclosure">
                    Signal direction is based on the post-publication market
                    reaction, not provider sentiment.
                  </p>
                )}
              </>
            );
          })()}
        </section>
      )}

      {/*
        Secondary deterministic detail. It sits below the decision and the
        plain-language evidence, but deliberately ABOVE the AI Explanation:
        `docs/PRODUCT_UX_CONTENT_GUIDE.md` §5.3 forbids positioning AI text
        more prominently than the Technical Bias and Risk Scenario it
        accompanies, so AI stays last among the result sections.
      */}
      {/* C. Signal */}
      <section className="vs-card" aria-labelledby="v3-signal-heading">
        <h2 id="v3-signal-heading" className="vs-card__title">
          Technical Signal
        </h2>

        {strategy.status === "AVAILABLE" && decision ? (
          <>
            <div className="vs-setup">
              <span className="vs-setup__group">
                <span className="vs-setup__label">
                  {decision.strategy_family === "NEWS"
                    ? "News Reaction Direction"
                    : "Technical Direction"}
                </span>
                <span
                  className="vs-badge"
                  data-direction={decision.direction}
                  data-testid="signal-direction"
                >
                  {decision.direction}
                </span>
              </span>
              {decision.signal_strength !== null && (
                <span className="vs-setup__group">
                  <span className="vs-setup__label">Signal Strength</span>
                  <span
                    className="vs-setup__value"
                    data-testid="signal-strength"
                  >
                    {decision.signal_strength} / 100
                  </span>
                </span>
              )}
            </div>

            <div className="vs-defs">
              <DefinitionRow label="Market Bias" value={marketBias} />
              <DefinitionRow
                label="Strategy Threshold"
                value={
                  decision.strategy_family === "NEWS"
                    ? "Not applicable — NEWS has no technical score."
                    : "BUY ≥ +4 · SELL ≤ −4"
                }
              />
              {decision.signal_strength === null && (
                <DefinitionRow
                  label="Signal Strength"
                  value={
                    <span data-testid="signal-strength-not-applicable">
                      {decision.strategy_family === "NEWS"
                        ? "Not applicable — the NEWS strategy does not use a score."
                        : "Unavailable for this result."}
                    </span>
                  }
                />
              )}
              {decision.strategy_score !== null &&
                decision.max_abs_strategy_score !== null && (
                  <DefinitionRow
                    label="Strategy Score"
                    value={`${decision.strategy_score} (scale ±${decision.max_abs_strategy_score})`}
                  />
                )}
            </div>

            <p
              className="vs-disclosure"
              data-testid="signal-strength-disclosure"
            >
              {SIGNAL_STRENGTH_DISCLOSURE}
            </p>
          </>
        ) : (
          <div data-testid="strategy-unavailable">
            <div className="vs-defs">
              <DefinitionRow label="Market Bias" value="Unavailable" />
              <DefinitionRow label="Technical Direction" value="Unavailable" />
              <DefinitionRow
                label="Strategy Score / Threshold"
                value="Unavailable"
              />
            </div>
            <Notice tone="warning">
              Strategy analysis is unavailable for this request
              {strategy.unavailable_reason
                ? `: ${newsStateCopy(strategy.unavailable_reason)}`
                : "."}
            </Notice>
          </div>
        )}
      </section>

      {/* B. Strategy / routing */}
      <section className="vs-card" aria-labelledby="v3-strategy-heading">
        <h2 id="v3-strategy-heading" className="vs-card__title">
          Strategy
        </h2>
        <div className="vs-grid">
          <Stat
            label="Requested Strategy"
            value={
              <span data-testid="requested-family">
                {familyLabel(analysis.requested_strategy_family)}
              </span>
            }
          />
          <Stat
            label="Selected Strategy"
            value={
              <span data-testid="selected-family">
                {familyLabel(analysis.selected_strategy_family)}
              </span>
            }
          />
        </div>

        {!wasAuto && (
          <Notice tone="warning">
            Alternative strategy result:{" "}
            {familyLabel(analysis.selected_strategy_family)}. Compare only with
            the same strategy and candle snapshot.
          </Notice>
        )}

        {mode === "advanced" && wasAuto && audit && (
          <>
            <p data-testid="auto-selected-line" className="vs-setup">
              <span className="vs-setup__label">Auto selected</span>
              <span className="vs-setup__value">
                {familyLabel(analysis.selected_strategy_family)}
              </span>
            </p>
            <div className="vs-defs">
              <DefinitionRow
                label="Selection Reason"
                value={autoSelectionReasonCopy(audit.selection_reason)}
              />
              <DefinitionRow
                label="News Status During Routing"
                value={audit.news_status}
              />
              {audit.news_degradation_reason && (
                <DefinitionRow
                  label="News Provider Limitation"
                  value={newsStateCopy(audit.news_degradation_reason)}
                />
              )}
            </div>
          </>
        )}
      </section>

      {/* A. Market context */}
      <section className="vs-card" aria-labelledby="v3-market-heading">
        <h2 id="v3-market-heading" className="vs-card__title">
          Market Overview
        </h2>
        <div className="vs-grid">
          <Stat
            label="Symbol"
            value={SYMBOL_DISPLAY_LABEL[overview.symbol] ?? overview.symbol}
          />
          <Stat label="Timeframe" value={overview.timeframe} />
          <Stat label="Provider" value={overview.market_data_provider} />
          <Stat
            label="Trading Style"
            value={
              TRADING_STYLE_LABEL[analysis.trading_style as TradingStyle] ??
              analysis.trading_style
            }
          />
          <Stat
            label="Candle Close"
            value={formatDecimalOrDash(overview.latest_closed_candle.close)}
          />
        </div>
        <div className="vs-meta">
          <span className="vs-meta__item">
            Last Closed Candle:{" "}
            <b>
              {formatUtcTimestamp(overview.latest_closed_candle.close_time)}
            </b>
          </span>
          <span className="vs-meta__item">
            Candle Open:{" "}
            <b>{formatUtcTimestamp(overview.latest_closed_candle.open_time)}</b>
          </span>
        </div>
      </section>

      <section className="vs-card" aria-labelledby="v3-explanation-heading">
        <span className="vs-ai-tag">AI · Non-authoritative</span>
        <h2 id="v3-explanation-heading" className="vs-card__title" style={{ marginTop: 8 }}>
          AI Explanation
        </h2>
        {explanationState === "loading" ? (
          <div aria-live="polite" aria-busy="true">
            <p style={{ marginTop: 0 }}>Generating AI Explanation...</p>
            <Skeleton height={14} width="90%" />
            <div style={{ height: 8 }} />
            <Skeleton height={14} width="70%" />
          </div>
        ) : explanation ? (
          <ExplanationResultView result={explanation} />
        ) : explanationState === "error" ? (
          <div>
            <Notice>
              AI Explanation is temporarily unavailable. The deterministic result above remains valid.
            </Notice>
            {onRetryExplanation && (
              <Button
                type="button"
                variant="secondary"
                onClick={onRetryExplanation}
                style={{ marginTop: 12 }}
              >
                Try Again
              </Button>
            )}
          </div>
        ) : (
          <Notice>The AI Explanation was not stored with this historical analysis artifact.</Notice>
        )}
      </section>

      {/* F. Technical metadata -- present and verifiable, visibly last. */}
      {mode === "advanced" && (
        <section className="vs-card" aria-labelledby="v3-meta-heading">
          <h2 id="v3-meta-heading" className="vs-card__title">
            Analysis Details
          </h2>
          <div
            className="vs-meta"
            style={{ marginTop: 0, paddingTop: 0, borderTop: 0 }}
          >
            <span className="vs-meta__item">
              Strategy Version:{" "}
              <b data-testid="version-strategy">
                {analysis.versions.strategy_version}
              </b>
            </span>
            <span className="vs-meta__item">
              Risk Version:{" "}
              <b data-testid="version-risk">{analysis.versions.risk_version}</b>
            </span>
            <span className="vs-meta__item">
              Contract Version:{" "}
              <b data-testid="version-contract">
                {analysis.versions.contract_version}
              </b>
            </span>
            {audit && (
              <span className="vs-meta__item">
                Router Version:{" "}
                <b data-testid="version-router">{audit.router_version}</b>
              </span>
            )}
          </div>
        </section>
      )}

    </div>
  );
}
