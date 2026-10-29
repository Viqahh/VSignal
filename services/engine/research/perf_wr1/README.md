# PERF-WR1 synthetic fixture policy

`synthetic-xauusd-trade-v0.1` is a pure research/test evaluator. Inputs must be invented fixtures; the module cannot authenticate data provenance and must never receive A10/A11 evidence or enter a production route. Every result carries `SYNTHETIC_TEST_ONLY`.

One `decision_id` is one decision. Identical retries deduplicate; conflicting retries fail. A BUY fills only at a strictly post-decision, pre-expiry Ask at or below its limit; a SELL uses Bid at or above its limit. The fill must remain between stop and target. Synthetic quote spread is explicit and must equal `Ask − Bid`. Bid/Ask already embeds that spread, so net arithmetic subtracts only the supplied adverse slippage, commission per side and other fees. Fixed units and all costs are required; none has a default. No partial fills or broker execution are modeled.

After fill, quotes are evaluated in input time order: BUY exits at Bid and SELL at Ask. An observed side-price quote crossing a target or stop closes at **that observed price**, including gaps beyond a barrier. A synthetic range is only an interval envelope: two possible touches are `AMBIGUOUS`; one possible touch is `UNRESOLVED`. It never proves a fill. If no barrier closes the trade, expiry requires a quote exactly at the expiry instant; otherwise the result stays `UNRESOLVED`. Unfilled, ambiguous, unresolved and explicitly excluded decisions remain in the ledger and coverage counts, outside the adjudicable Win Rate denominator.

No XAUUSD performance, Monex parameters, real spread or statistical validity can be inferred from these fixtures. Real-data evaluation and publication require separate PERF-WR2 and access approval.
