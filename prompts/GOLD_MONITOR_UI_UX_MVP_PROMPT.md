# Gold Monitor UI/UX MVP (owner prompt, 24 Nov 2026)

Parallel non-release workstream. Base `9867841`. Owner authorized implementation, local verification and one PR;
merge, deployment and runtime refresh stay with the owner.

- Five tabs on the platform Gold Monitor: Overview (default), Monitoring, Auto Trading, Kinerja, Peringatan Pintar.
- Auto Trading by progressive disclosure: policy and risk summary, profile cards, active timeframes, Umum/M15/H1
  parameters with explicit inheritance, daily risk, advanced settings, Save/Start/Pause/Stop.
- Evidence classes (backtest, simulated, MT5 Demo, shadow) never mixed; shadow shown as not integrated.
- Every existing setting, safety gate and API contract preserved. Indonesian copy, one dark theme,
  375/768/1024/1440 px. Not in scope: strategies, notifications delivery, new data pipelines, installed runtime,
  MT5 terminals, StarEA, shadow collector, owner policy.
