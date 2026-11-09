import { describe, expect, it } from "vitest";
import {
  buildAnalysisV3Fixture,
  buildAutoRoutedV3Fixture,
  buildNewsNoFreshEventV3Fixture,
  buildNewsUnavailableV3Fixture,
  buildNewsV3Fixture,
  buildNoTradeNoEntryV3Fixture,
} from "../fixtures/analysisV3";

/**
 * P0 regression. A fixture that the engine could never emit is worse than
 * no fixture: it lets the UI be reviewed against an impossible artifact.
 *
 * `services/engine/app/multi_strategy/risk.py` sets
 * `RiskDecisionV3.direction` to either `strategy_decision.direction`
 * (the accepted plan) or `NO_TRADE` (every rejection path), and always
 * sets `candidate_direction` to `strategy_decision.direction`. So a BUY
 * risk plan under a SELL strategy decision is unreachable in production.
 *
 * `buildNewsV3Fixture` previously overrode `strategy_analysis` to SELL
 * without overriding the inherited BUY `risk_scenario`, and rendered as
 * "Final Trade Decision BUY" beside "News Reaction Direction SELL".
 */
describe("v3 fixtures cannot encode an impossible direction pairing", () => {
  const fixtures = {
    trendFollowing: buildAnalysisV3Fixture(),
    autoRouted: buildAutoRoutedV3Fixture(),
    news: buildNewsV3Fixture(),
    newsUnavailable: buildNewsUnavailableV3Fixture(),
    newsNoFreshEvent: buildNewsNoFreshEventV3Fixture(),
    noTradeNoEntry: buildNoTradeNoEntryV3Fixture(),
  };

  for (const [name, analysis] of Object.entries(fixtures)) {
    it(`${name}: risk direction is the strategy direction or NO_TRADE`, () => {
      const strategyDirection = analysis.strategy_analysis.decision?.direction;
      const risk = analysis.risk_scenario.decision;
      if (!risk) return; // No risk decision: nothing to contradict.

      expect(risk.candidate_direction).toBe(strategyDirection);
      expect([strategyDirection, "NO_TRADE"]).toContain(risk.direction);
    });

    it(`${name}: a directional plan's levels sit on the correct side of entry`, () => {
      const risk = analysis.risk_scenario.decision;
      if (!risk || risk.direction === "NO_TRADE") return;

      const entry = Number(analysis.risk_scenario.reference_entry);
      const stop = Number(risk.stop);
      const target = risk.targets.find((item) => item.level === 1);
      expect(Number.isFinite(entry)).toBe(true);

      if (risk.direction === "BUY") {
        expect(stop).toBeLessThan(entry);
        if (target) expect(Number(target.price)).toBeGreaterThan(entry);
      } else {
        expect(stop).toBeGreaterThan(entry);
        if (target) expect(Number(target.price)).toBeLessThan(entry);
      }
    });

    /*
      The same defect class one level down. "Why This Signal?" renders
      the per-rule contributions beside the strategy score, so a
      breakdown that does not add up to that score explains a signal the
      decision never had. Two fixtures carried one: an inherited +6 set
      under a declared score of 1, and a single +2 rule under a declared
      score of 4.
    */
    it(`${name}: the rule contributions add up to the strategy score`, () => {
      const decision = analysis.strategy_analysis.decision;
      if (!decision || decision.strategy_score === null) return;

      const total = decision.contributions.reduce(
        (sum, contribution) => sum + contribution.score,
        0,
      );
      expect(total).toBe(decision.strategy_score);
    });

    /*
      NEWS chronology. `evaluate_news` only returns a direction when the
      event published BEFORE the analysed candle closed -- otherwise it
      takes the `NEWS_AWAITING_POST_PUBLICATION_CANDLE` branch and
      returns NO_TRADE with no anchor. And `_find_reaction_anchor` picks
      the latest closed candle with `close_time <= published_at`, so the
      anchor is a PRE-EVENT candle, never the one being analysed.

      A fixture with a 15:08 event on a candle that closed at 14:59:59.999
      rendered as an actionable SELL -- a setup the engine cannot produce.
    */
    it(`${name}: a directional NEWS event precedes the candle it is read on`, () => {
      const decision = analysis.strategy_analysis.decision;
      const evidence = analysis.strategy_analysis.news_evidence;
      if (!evidence || !decision || decision.direction === "NO_TRADE") return;

      const published = Date.parse(evidence.event.published_at);
      const candleClose = Date.parse(
        analysis.market_overview.latest_closed_candle.close_time,
      );
      expect(published).toBeLessThan(candleClose);

      // A direction requires a measured reaction, so the anchor is set.
      expect(evidence.reaction_anchor_close_time).not.toBeNull();
      expect(
        Date.parse(evidence.reaction_anchor_close_time as string),
      ).toBeLessThanOrEqual(published);
    });
  }
});
