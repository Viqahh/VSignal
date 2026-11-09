/**
 * The decision header.
 *
 * GATE A: the final decision, the instrument it belongs to, its timeframe
 * and its freshness were previously spread across the first and fourth
 * cards, so the single most important fact on the page was never the first
 * thing read. This states all four at the top, once.
 *
 * It is deliberately a restatement, never a second source:
 * - `decision` is the value the caller already renders in its own card --
 *   this component derives nothing and recomputes nothing.
 * - No price appears here. Entry/SL/TP keep exactly one home, in the risk
 *   card, so a level can never be read off two places and disagree.
 * - An unavailable decision renders "Unavailable", never a fabricated
 *   NO_TRADE, and never an empty badge.
 */
export function DecisionHeader({
  symbol,
  decision,
  meta,
  freshnessLabel,
  freshness,
  freshnessValueTestId,
  testIdPrefix,
}: {
  symbol: string;
  decision: string | null;
  meta: readonly string[];
  freshnessLabel: string;
  freshness: string;
  /** Lets a caller keep an already-shipped test id on the timestamp when
   * the header takes it over from a card below. */
  freshnessValueTestId?: string;
  testIdPrefix: string;
}) {
  return (
    <section className="vs-card vs-decision" aria-labelledby={`${testIdPrefix}-heading`}>
      <div className="vs-decision__top">
        <h2
          id={`${testIdPrefix}-heading`}
          className="vs-decision__symbol"
          data-testid={`${testIdPrefix}-symbol`}
        >
          {symbol}
        </h2>
        <span className="vs-decision__verdict">
          <span className="vs-decision__verdict-label">Final Trade Decision</span>
          {decision ? (
            <span
              className="vs-badge vs-badge--lg"
              data-direction={decision}
              data-testid={`${testIdPrefix}-direction`}
            >
              {decision}
            </span>
          ) : (
            <span
              className="vs-badge vs-badge--lg"
              data-testid={`${testIdPrefix}-direction`}
            >
              Unavailable
            </span>
          )}
        </span>
      </div>

      {meta.length > 0 && (
        <p className="vs-decision__meta" data-testid={`${testIdPrefix}-meta`}>
          {meta.join(" · ")}
        </p>
      )}

      <p className="vs-decision__freshness" data-testid={`${testIdPrefix}-freshness`}>
        {freshnessLabel}: <b data-testid={freshnessValueTestId}>{freshness}</b>
      </p>
    </section>
  );
}
