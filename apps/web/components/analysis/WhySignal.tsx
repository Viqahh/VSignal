"use client";

/**
 * "Why This Signal?" -- the deterministic rule evidence, for a reader who
 * does not know the rule vocabulary.
 *
 * Replaces the developer-oriented Technical Evidence card. It is a
 * PRESENTATION of `contributions`/`indicators` the accepted contract
 * already carries:
 * - every score shown is the contract's own signed score, never summed,
 *   rescaled, averaged or re-derived here;
 * - the label and the one-line detail restate what the rule tests; a rule
 *   is only in the list because it fired, so neither invents a value;
 * - an unknown rule still renders, with its reworded identifier and its
 *   score, and no invented explanation;
 * - no AI text appears here. This card is deterministic evidence only.
 *
 * Supporting and opposing are split by whether a contribution's sign
 * AGREES with the decision, not by the sign alone. On a SELL, a negative
 * (bearish) contribution is what supports the decision and a positive one
 * argues against it; grouping by raw sign told a short seller that every
 * bearish rule opposed their trade. The scores themselves are never
 * touched -- only which heading they sit under.
 */

import { ruleCopy } from "../../lib/product/evidenceLabels";

export type EvidenceItem = {
  /** Raw contract identifier, shown under Advanced Details. */
  id: string;
  /** Signed score exactly as the contract carries it. */
  score: number;
  /** Optional pre-resolved label, for surfaces with their own vocabulary. */
  label?: string;
  /** Optional factual detail line. */
  detail?: string;
  /** Optional raw diagnostic string for Advanced Details. */
  diagnostic?: string;
};

function signed(score: number): string {
  return score > 0 ? `+${score}` : `${score}`;
}

function EvidenceRow({ item }: { item: EvidenceItem }) {
  const copy = ruleCopy(item.id);
  const label = item.label ?? copy.label;
  const detail = item.detail ?? copy.detail;
  return (
    <li className="vs-why__row">
      <span className="vs-why__text">
        <span className="vs-why__label">{label}</span>
        {detail && <span className="vs-why__detail">{detail}</span>}
      </span>
      <span
        className="vs-why__score"
        data-sign={item.score > 0 ? "positive" : item.score < 0 ? "negative" : "neutral"}
      >
        {signed(item.score)}
      </span>
    </li>
  );
}

export function WhySignal({
  items,
  emptyNote,
  advanced,
  outcome = "BUY",
  headingId = "why-signal-heading",
  testId = "why-signal",
}: {
  items: readonly EvidenceItem[];
  /** Shown instead of the lists when there is no scored evidence. */
  emptyNote: string;
  /** Extra diagnostic rows for the collapsible section. */
  advanced?: readonly string[];
  /**
   * What the engine actually concluded. The direction decides which sign
   * supports it. A NO_TRADE result still has evidence, but that evidence
   * produced no direction -- so the card neither heads it "supports this
   * direction" nor picks a supporting sign, and groups bullish/bearish.
   */
  outcome?: "BUY" | "SELL" | "NO_TRADE";
  headingId?: string;
  testId?: string;
}) {
  const noTrade = outcome === "NO_TRADE";
  // On a SELL the decision is bearish, so a negative score is the one
  // that argues FOR it. NO_TRADE supports nothing, so it keeps the
  // neutral bullish/bearish split.
  const agrees = (item: EvidenceItem) =>
    outcome === "SELL" ? item.score < 0 : item.score > 0;
  const supporting = items.filter((item) => item.score !== 0 && agrees(item));
  const opposing = items.filter((item) => item.score !== 0 && !agrees(item));
  const neutral = items.filter((item) => item.score === 0);

  return (
    <section className="vs-card" aria-labelledby={headingId} data-testid={testId}>
      <h2 id={headingId} className="vs-card__title">
        {noTrade ? "Why No Trade?" : "Why This Signal?"}
      </h2>

      {noTrade && (
        <p className="vs-why__lead" data-testid={`${testId}-no-trade-lead`}>
          The rules below were scored, but together they did not produce a
          valid trade — so no direction, entry, stop or target is offered.
        </p>
      )}

      {items.length === 0 ? (
        <p className="vs-empty-note" data-testid={`${testId}-empty`}>
          {emptyNote}
        </p>
      ) : (
        <>
          <EvidenceGroup
            title={noTrade ? "Pointed bullish" : "Supports this direction"}
            tone="positive"
            items={supporting}
            testId={`${testId}-supporting`}
          />
          <EvidenceGroup
            title={noTrade ? "Pointed bearish" : "Argues against it"}
            tone="negative"
            items={opposing}
            testId={`${testId}-opposing`}
          />
          <EvidenceGroup
            title="Neutral"
            tone="neutral"
            items={neutral}
            testId={`${testId}-neutral`}
          />
        </>
      )}

      {/*
        Only meaningful when scores are actually on screen. On a scoreless
        result (NEWS) or an unavailable one there is no "+3" to
        misread, and the disclaimer is noise that implies a score exists.
      */}
      {items.length > 0 && (
        <p className="vs-disclosure" data-testid={`${testId}-score-note`}>
          These are rule scores from the deterministic engine — they show
          how much each rule moved the total, not a confidence level, a win
          probability, or a chance of profit.
        </p>
      )}

      {(items.length > 0 || (advanced?.length ?? 0) > 0) && (
        <details className="vs-advanced" data-testid={`${testId}-advanced`}>
          <summary className="vs-advanced__summary">Advanced Details</summary>
          <div className="vs-advanced__body">
            {items.length > 0 && (
              <div className="vs-defs">
                {items.map((item) => (
                  <div className="vs-def" key={item.id}>
                    <span className="vs-def__label">{item.id}</span>
                    <span className="vs-def__value">
                      {item.diagnostic ?? signed(item.score)}
                    </span>
                  </div>
                ))}
              </div>
            )}
            {(advanced?.length ?? 0) > 0 && (
              <ul className="vs-list" style={{ marginTop: "var(--s3)" }}>
                {advanced?.map((note) => <li key={note}>{note}</li>)}
              </ul>
            )}
          </div>
        </details>
      )}
    </section>
  );
}

function EvidenceGroup({
  title,
  tone,
  items,
  testId,
}: {
  title: string;
  tone: "positive" | "negative" | "neutral";
  items: readonly EvidenceItem[];
  testId: string;
}) {
  if (items.length === 0) return null;
  return (
    <div className="vs-why__group" data-tone={tone} data-testid={testId}>
      <h3 className="vs-why__group-title">{title}</h3>
      <ul className="vs-why__list">
        {items.map((item) => (
          <EvidenceRow key={item.id} item={item} />
        ))}
      </ul>
    </div>
  );
}
