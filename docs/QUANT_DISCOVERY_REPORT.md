# Quantitative discovery — consolidated report (25 Nov 2026)

## Decision: NO_GO. No experiment was run. No candidate qualifies for forward validation.

Public evidence was searched, three genuinely new hypotheses were ranked, and each was checked against the frozen gates
**before** any outcome. None can plausibly pass: the best published effect, even if fully intact, gives an expected
profit factor of about 1.19 (gate 1.3) and t = 1.7 over the available 560 decisions. Testing it anyway would spend the
multiple-testing budget on a result whose failure is already expected, or produce a pass by luck.

No configuration, parameter or split was frozen or scored; 0 of the 24 allowed were used. 2026 was not loaded. Nothing in
production, the collector, frozen candidates, ledgers, policy or runtime changed.

## Ranked hypotheses

| # | Hypothesis | Rationale and evidence | Data here | Feasibility | Verdict |
|---|---|---|---|---|---|
| 1 | Session premium: long gold in Asian hours, weak or short in the West | Eastern physical demand. [Blose and Gondhalekar 2014](https://ideas.repec.org/a/taf/apeclt/v21y2014i18p1269-1272.html): overnight futures returns positive and day returns negative 1985-2012, asymmetry *much weaker over time* (as summarized by search; full text not read). [Blose, Gondhalekar and Kort 2018](https://ideas.repec.org/a/spr/jecfin/v42y2018i3d10.1007_s12197-017-9403-0.html): same pattern, economically important after costs (abstract). [Donati and Jung, CBS thesis](https://research-api.cbs.dk/ws/portalfiles/portal/59803241/651553_Thesis_Contract_13383.pdf), 2001-2018: 18:00-02:00 New York +12.3%/yr, 11:00-02:00 +18.6%/yr, 02:00-11:00 -10.0%/yr; absent in half the years; long leg +1.7%/yr after costs in its last subsample; none beats holding after costs. [Quantpedia](https://quantpedia.com/dangers-of-relying-on-ohlc-prices-the-case-of-overnight-drift-in-gdx-etf/) warns that much of the related ETF effect is an opening-price artifact | yes (clean M1) | expected PF 1.06-1.19, t 0.6-1.7 | **fails the gate arithmetic** |
| 2 | Market intraday momentum into the 13:30 New York settlement | Hedging of short gamma and leveraged ETFs. [Baltussen, Da, Lammers and Martens, JFE 2021](https://www3.nd.edu/~zda/intramom.pdf): gold is one of 21 commodity futures, 1974-2020; commodity R² of the day's return on the last half hour is 0.23% (1974-99) and **0.12% (2000-20)**; transaction costs not considered by the authors. Related: [Chinese metal futures](https://acfr.aut.ac.nz/__data/assets/pdf_file/0008/686816/4a-Z-Ivy-Zhou.pdf) (snippet only) | yes | R² 0.12% is a gross mean/spread of about 0.035, PF about 1.09 **before** costs; 30 minutes cannot earn back about 2 bp | **fails before costs** |
| 3 | Drift around scheduled US releases | Informed trading. [Kurov, Sancetta, Strasser and Wolfe](https://www.skidmore.edu/economics/documents/KSSW2017-PriceDriftBeforeUSMacroeconomicNews.pdf): drift starts about 30 minutes before some releases, about 40% of total adjustment; gold coverage not confirmed. [Lucca and Moench](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.pdf): pre-FOMC drift in equities, none in Treasuries or for other releases | **no**: no dated release archive with consensus | direction needs the surprise; FOMC alone is 8 a year against a 300-trade gate | **blocked by data and sample** |

### Feasibility numbers (`services/engine/research/discovery/feasibility.json`)

Published effect, this broker's measured spread, the frozen costs, and only the *spread* of window returns 2022-25 (means
removed and never printed). Prices near the median 2,325 USD.

| Window (New York) | Published gross bp/day | Cost bp | Net if intact | Outcome SD bp | Expected PF | t at 560 | Trades for 80% power |
|---|---|---|---|---|---|---|---|
| Long 18:00-02:00 | 4.88 | 3.01 (36% of entries over the 0.50 cap) | 1.87 | 43 | 1.11 | 1.02 | 4,198 |
| Long 20:00-02:00 | 3.45 | 2.28 | 1.17 | 38 | 1.08 | 0.73 | 8,338 |
| Long 11:00-02:00 | 7.38 | 3.31 (one assumed swap) | 4.07 | 58 | 1.19 | 1.67 | 1,572 |
| Short 02:00-11:00 | 3.97 | 2.20 | 1.77 | 73 | 1.06 | 0.57 | 13,396 |

PF 1.3 needs mean/spread of 0.105; the best window reaches 0.071. These use the *published* size, which post-publication
decay and selection make optimistic. The long windows would also have to beat the always-BUY control, which gold's rise makes
harder. Normal outcomes are assumed for PF; a stop does not create expectancy (below). Four effects were only *sized*, not tested.

## Reviewed and not ranked

| Approach | Why not |
|---|---|
| Order flow / order book | Strong evidence is contemporaneous and at seconds ([Cont-type work](https://arxiv.org/pdf/2112.02947), [order-book events](https://arxiv.org/pdf/1011.6402)), not M15/H1; no COMEX depth here, broker quotes on 11 dates only, OTC tick volume is not traded volume |
| [Forecast-to-Fill, arXiv 2511.08571](https://arxiv.org/abs/2511.08571) | Daily trend/momentum with ATR exits: duplicates rejected D1 and trend families. Its abstract claims 43% CAGR at 15% volatility with 0.52% maximum drawdown, which is not credible together; not replicated |
| Technical rules at 5 minutes ([Batten et al.](https://eprints.soton.ac.uk/411993/)) | Moving-average rules: duplicates the 240 |
| London-fix drift | Concentrated in 2007-2011 in the thesis; fix windows already rejected in V1 |
| Opening range, failed break, regime, volatility gates | V1 families A and C |
| USD, real yields, divergence | V1 B, V2 M and F |
| Silver, Shanghai lead-lag | Silver intraday not available here; literature finds COMEX leading ([UTS](https://opus.lib.uts.edu.au/bitstream/10453/41414/4/GoldILS%20JFutMkt%20Forthcoming.pdf)), no net-of-cost evidence found |
| Adaptive stops, targets, trailing | [Kaminski and Lo](https://dspace.mit.edu/handle/1721.1/114876): stops add nothing without return predictability; agrees with the Adaptive ablations |
| Public code and blog back-tests (GitHub, MQL5) | No reproducible, point-in-time, cost-inclusive gold study found |

## Data integrity and preserved evidence

PR 100 is unchanged in substance: quarantined gold, corrected Adaptive figures beside the originals, V1 and V2 negative
results, the Kinerja notice. Current `main` (through P2, PR 103) is merged into this branch; Product Development text
and its next action are kept verbatim, and the 20 roadmap rows and P1-P6 table are kept.

## Exact blockers

1. **Sample size against effect size.** 2.2 clean out-of-sample years cannot separate effects this small. Need 1,600 to 13,000
   independent daily trades (6 to 50 years) or a materially larger effect. Broker M1 starts May 2022.
2. **Cost.** About 2-3 bp a round trip against 3-7 bp published gross effects.
3. **Unexposed data.** None for 2022-26; only a new forward window can confirm, and the hypotheses above would need years.
4. **Dated events with consensus**, COMEX depth, broker swap: unavailable (V2 report, owner actions).

**What would reopen this:** gold M1 with spreads for 2010-2021 (lawful source), a dated consensus archive, or the frozen H1
shadow candidate reaching its own forward verdict. Otherwise no further research phase is recommended.

## Limits of this review

Standard web searches and the four papers that could be opened (Baltussen et al., the CBS thesis, the UTS paper,
Forecast-to-Fill); other items rest on abstracts or search summaries and are marked so. The `vsignal-mvp` skill is not installed.

Track status: Q1, Q2 COMPLETED (`NO_CANDIDATE_PASSED`); Q3 COMPLETED (`NO_GO`, accepted); Q4 DEFERRED; Q5 RUNNING; Q6 BLOCKED.

## Checks

Engine suite on this branch after merging `main` through PR 102: 6,995 pass, 312 skipped, 3 fail (the long-known three, roadmap item
15); web 866 unit tests and typecheck pass; V2 results still reproduce exactly. After the later merge of PR 103 the research,
shadow, platform and web suites were run again; the PR states the result.
