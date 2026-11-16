/**
 * A2C -- the structured interpretation sections of Chart Review
 * (`chart-reading-schema-v0.2`).
 *
 * Three rules shape every component here:
 *
 * 1. **A section with nothing in it does not render.** An empty card is
 *    noise, and a placeholder ("no structure detected") states a finding
 *    the provider did not make. Absence is shown once, by the parent.
 * 2. **Nothing is derived.** Every value displayed is a field the engine
 *    validated. No count, ratio, score, ranking or ordering is computed
 *    from the reading -- a derived number would be a VSignal claim about
 *    a screenshot, which is exactly what the contract forbids.
 * 3. **Scenarios are framed before they are read.** The conditional
 *    framing is part of the section, not a footnote, because a
 *    bullish/bearish heading is the one place a reader could mistake
 *    interpretation for a signal.
 *
 * Styling reuses the existing dark/gold primitives (`vs-card`,
 * `vs-grid`, `vs-stat`, `vs-badge`, `vs-advanced`, `vs-ai-evidence`)
 * plus the four `vs-interp*` rules added for compact sub-cards.
 */

import type {
  ChartReading,
  ConditionalScenarioReading,
  IndicatorReading,
  LevelZoneReading,
  MarketStructureReading,
} from "../../lib/contracts/chartReview";
import { formatDecimalOrDash } from "../../lib/format/decimal";
import {
  LEVEL_INTERACTION_COPY,
  LEVEL_KIND_COPY,
  MOMENTUM_COPY,
  SCENARIO_BIAS_COPY,
  STRUCTURE_PHASE_COPY,
  SWING_LABEL_COPY,
  TREND_DIRECTION_COPY,
} from "../../lib/product/copy";

function Chips({ items, label }: { items: readonly string[]; label: string }) {
  if (items.length === 0) return null;
  return (
    <ul className="vs-chips" aria-label={label}>
      {items.map((item, index) => (
        <li key={`${item}-${index}`} className="vs-badge">
          {item}
        </li>
      ))}
    </ul>
  );
}

function Evidence({ items }: { items: readonly string[] }) {
  const visible = items.filter((item) => item.trim().length > 0);
  if (visible.length === 0) return null;
  return (
    <ul className="vs-ai-evidence" aria-label="Visual evidence">
      {visible.map((item, index) => (
        <li key={`${item}-${index}`}>{item}</li>
      ))}
    </ul>
  );
}

/** 2. Market Structure */
export function MarketStructureSection({ structure }: { structure: MarketStructureReading }) {
  const swings = structure.swing_sequence.map((label) => SWING_LABEL_COPY[label]);

  return (
    <section className="vs-card" aria-labelledby="chart-structure-heading">
      <h2 id="chart-structure-heading" className="vs-card__title">
        Market Structure
      </h2>
      <div className="vs-grid">
        <div className="vs-stat">
          <span className="vs-stat__label">Trend</span>
          <span className="vs-stat__value">
            {structure.trend_direction ? TREND_DIRECTION_COPY[structure.trend_direction] : "—"}
          </span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Phase</span>
          <span className="vs-stat__value">
            {structure.phase ? STRUCTURE_PHASE_COPY[structure.phase] : "—"}
          </span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Momentum</span>
          <span className="vs-stat__value">
            {structure.momentum ? MOMENTUM_COPY[structure.momentum] : "—"}
          </span>
        </div>
      </div>
      {swings.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <span className="vs-stat__label">Swing Sequence</span>
          <div style={{ marginTop: 6 }}>
            <Chips items={swings} label="Swing sequence" />
          </div>
        </div>
      )}
      {structure.evidence.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <span className="vs-stat__label">What The AI Says It Saw</span>
          <div style={{ marginTop: 6 }}>
            <Evidence items={structure.evidence} />
          </div>
        </div>
      )}
    </section>
  );
}

/**
 * 3. Support & Resistance.
 *
 * Two shapes reach this section. A v0.2 reading carries evidenced
 * `zones`; a v0.1 reading (or a v0.2 one where the provider found levels
 * but could not justify them as zones) carries only flat decimal
 * `supports`/`resistances`. Both render, and they are not merged: a bare
 * level has no evidence, no interaction and no invalidation, so dressing
 * it up as a zone would manufacture the very justification the zone
 * schema exists to require. This is also the accepted fallback for the
 * level list -- A2C renders no pixel overlay (spec §19.7).
 */
export function LevelZonesSection({
  zones,
  supports = [],
  resistances = [],
}: {
  zones: readonly LevelZoneReading[];
  supports?: readonly string[];
  resistances?: readonly string[];
}) {
  return (
    <section className="vs-card" aria-labelledby="chart-levels-heading">
      <h2 id="chart-levels-heading" className="vs-card__title">
        Support &amp; Resistance
      </h2>
      <p style={{ color: "var(--muted)", fontSize: 13, margin: "0 0 12px" }}>
        Levels the AI reports seeing drawn or respected in your screenshot. They come from the
        image, not from market data, and they are not entry or stop prices.
      </p>
      {(supports.length > 0 || resistances.length > 0) && (
        <div className="vs-grid" style={{ marginBottom: zones.length > 0 ? 12 : 0 }}>
          {supports.length > 0 && (
            <div className="vs-stat">
              <span className="vs-stat__label">Support Levels Read</span>
              <span className="vs-stat__value">
                {supports.map((level) => formatDecimalOrDash(level)).join(", ")}
              </span>
            </div>
          )}
          {resistances.length > 0 && (
            <div className="vs-stat">
              <span className="vs-stat__label">Resistance Levels Read</span>
              <span className="vs-stat__value">
                {resistances.map((level) => formatDecimalOrDash(level)).join(", ")}
              </span>
            </div>
          )}
        </div>
      )}
      <div className="vs-interp">
        {zones.map((zone, index) => (
          <article className="vs-interp__item" key={`${zone.kind}-${zone.lower}-${index}`}>
            <div className="vs-interp__head">
              <span className="vs-badge">{LEVEL_KIND_COPY[zone.kind]}</span>
              <span className="vs-interp__price">
                {formatDecimalOrDash(zone.lower)}
                {zone.upper !== null && zone.upper !== zone.lower
                  ? ` – ${formatDecimalOrDash(zone.upper)}`
                  : ""}
              </span>
            </div>
            <Chips
              items={zone.interactions.map((item) => LEVEL_INTERACTION_COPY[item])}
              label="Observed interactions"
            />
            <Evidence items={zone.evidence} />
            {zone.invalidation !== null && zone.invalidation.trim().length > 0 && (
              <div className="vs-stat">
                <span className="vs-stat__label">No Longer Holds If</span>
                <span style={{ fontSize: 14 }}>{zone.invalidation}</span>
              </div>
            )}
          </article>
        ))}
      </div>
    </section>
  );
}

/** 4. Visible Indicators */
export function IndicatorsSection({
  indicators,
}: {
  indicators: readonly IndicatorReading[];
}) {
  return (
    <section className="vs-card" aria-labelledby="chart-indicators-heading">
      <h2 id="chart-indicators-heading" className="vs-card__title">
        Visible Indicators
      </h2>
      <p style={{ color: "var(--muted)", fontSize: 13, margin: "0 0 12px" }}>
        Only indicators the AI reports as legible appear here. An indicator it cannot read is left
        out rather than inferred.
      </p>
      <div className="vs-interp">
        {indicators.map((indicator, index) => (
          <article className="vs-interp__item" key={`${indicator.name}-${index}`}>
            <div className="vs-interp__head">
              <span className="vs-stat__value">{indicator.name}</span>
              <span className="vs-interp__price">
                {indicator.reading !== null && indicator.reading.trim().length > 0
                  ? indicator.reading
                  : "Not Visible"}
              </span>
            </div>
            {indicator.interpretation !== null &&
              indicator.interpretation.trim().length > 0 && (
                <p style={{ margin: 0, fontSize: 14, lineHeight: 1.6 }}>
                  {indicator.interpretation}
                </p>
              )}
          </article>
        ))}
      </div>
    </section>
  );
}

/** 5. Bullish / Bearish Scenarios */
export function ScenariosSection({
  scenarios,
}: {
  scenarios: readonly ConditionalScenarioReading[];
}) {
  return (
    <section className="vs-card" aria-labelledby="chart-scenarios-heading">
      <h2 id="chart-scenarios-heading" className="vs-card__title">
        Bullish / Bearish Scenarios
      </h2>
      <div className="vs-notice" role="note" style={{ marginBottom: 12 }}>
        These are conditional descriptions for study, not trade signals. Neither is predicted,
        neither is ranked, and nothing here tells you to buy or sell. Only the Technical Bias from
        authoritative market data decides anything.
      </div>
      <div className="vs-interp">
        {scenarios.map((scenario) => (
          <article className="vs-interp__item" key={scenario.bias}>
            <div className="vs-interp__head">
              <span className="vs-badge">{SCENARIO_BIAS_COPY[scenario.bias]}</span>
            </div>
            <div className="vs-stat">
              <span className="vs-stat__label">Would Activate If</span>
              <span style={{ fontSize: 14 }}>{scenario.trigger}</span>
            </div>
            {scenario.confirmation !== null && scenario.confirmation.trim().length > 0 && (
              <div className="vs-stat">
                <span className="vs-stat__label">Further Confirmation</span>
                <span style={{ fontSize: 14 }}>{scenario.confirmation}</span>
              </div>
            )}
            <div className="vs-stat">
              <span className="vs-stat__label">Would Be Invalidated If</span>
              <span style={{ fontSize: 14 }}>{scenario.invalidation}</span>
            </div>
            <Evidence items={scenario.evidence} />
          </article>
        ))}
      </div>
    </section>
  );
}

/**
 * True when the reading carries at least one interpretation block. Used
 * by the parent to decide whether to say "no interpretation" once,
 * rather than having four sections each say it.
 */
export function hasInterpretation(reading: ChartReading): boolean {
  return (
    reading.market_structure != null ||
    reading.level_zones.length > 0 ||
    reading.indicator_readings.length > 0 ||
    reading.conditional_scenarios.length > 0
  );
}

/** True when section 3 has anything at all to show -- v0.2 zones or the
 * v0.1 flat candidate lists. */
export function hasLevels(reading: ChartReading): boolean {
  return (
    reading.level_zones.length > 0 ||
    reading.support_candidates.length > 0 ||
    reading.resistance_candidates.length > 0
  );
}
