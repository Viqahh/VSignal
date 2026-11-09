# PERF-UI MVP — Performance dashboard presentation

The existing gated `/performance` page now compares A12-published TP-vs-SL rates in the selected historical breakdown. The chart follows one published dimension at a time; instrument, timeframe and year rows use the same response as the table. Bars only position the published decimal string. The adjacent text keeps each row's numerator, denominator, sample size, Resolution Rate and warnings. Missing or suppressed rates have no bar. Year comparison requires valid published year keys; otherwise it says unavailable. Outcome counts remain separate context, not a pie or computed share.

The selected historical row is highlighted in the chart and table. Forward evidence keeps its A13-restricted target selection, existing outcome counts and suppressed-rate behavior. The unavailable-only WR3 Simulated Trade Win Rate section remains separate and N/A in both evidence classes. Showcase renders the chart's empty shape without a loader or values.

This is a presentation change. It adds no evidence source, public API, calculation, filter intersection, execution assumption, publication approval or production enablement. Instrument × timeframe comparisons and a fabricated year trend remain unavailable.
