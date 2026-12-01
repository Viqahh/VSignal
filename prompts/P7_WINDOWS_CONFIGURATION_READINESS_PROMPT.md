# P7 — Windows configuration readiness (owner-authorized, 1 Dec 2026)

Resolve the confirmed limitation that the VPS engine cannot receive market-data
provider settings, AI credentials, the History signing key and a History database.

- Support the market-data provider settings, `AI_PROVIDER`, Gemini/OpenAI keys,
  `BINANCE_BASE_URL`, `VSIGNAL_HISTORY_SIGNING_KEY` and `DATABASE_URL`.
- Sensitive values go through the existing Windows DPAPI secret store: never plaintext
  `settings.json`, Git, command-line arguments or logs. Strict validation stays;
  unknown settings are refused.
- Support an independent company PostgreSQL database migrated through `0007`.
- Keep `VENDOR` defaults, `MT5_REFERENCE` certification gates and every disabled
  execution default. Keep macOS and Windows state, credentials and accounts independent.
- Update the installer, configuration example, validator and IT handover. Run targeted
  configuration, launcher, secret-handling and integration tests only.
- Do not claim native Windows acceptance without Windows execution. Do not touch
  production Neon, Vercel routing, the owner's Mac runtime, cTrader credentials, API
  plans, trading or notification capabilities. Commit and push to the existing PR;
  merge only with owner approval.
