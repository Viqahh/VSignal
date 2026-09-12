# VSignal R2A — Full-Market Direction Dataset Build Report (`r2-full-market-dataset-v0.1`)

1. **What exactly is one R2A row?** Every closed, feature-ready candle in the approved 2022-2024 development window — `trend-baseline-v0.1` and `risk-v0.1` never gate row inclusion; this is the defining R2 change.
2. **What timestamp is the model allowed to know?** Information known at or before the close of analysis candle `t` only. Next-bar open, barriers, the label, and its resolution are label/audit only.
3. **What is the prediction target?** First ±1.0 ATR14(t) directional barrier touch (BUY/SELL) or neither within the frozen horizon (NO_TRADE), referenced from the next-bar open — a research label, not a production recommendation or a profitability claim.
4. **How many candidate opportunities exist?** 549840 (= every feature-ready closed candle in-window); label-available=545937, unavailable=3903.
5. **What is the class balance?** BUY=259532, SELL=267327, NO_TRADE=19078 (directional share=0.9582042048595956, NO_TRADE share=0.03469736650662011). Not a profitability or validated-edge claim.
6. **Why is unresolved same-bar ambiguity UNAVAILABLE, not a guess?** A symmetric direction label has no conservative default side (unlike Phase 7's SL-first P&L convention) — `UNAVAILABLE_AMBIGUOUS` after exhausting the frozen lower-timeframe hierarchy, never a guessed direction.
7. **Was any 2025 candle used to resolve a label?** No — `label_expires_at` is checked against the frozen 2025-01-01 boundary before any horizon scan runs.
8. **Was any 2026 data accessed?** No.
9. **What dataset version was produced?** `vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`.

Leakage audit: has_fail=False, critical_fail=False.
