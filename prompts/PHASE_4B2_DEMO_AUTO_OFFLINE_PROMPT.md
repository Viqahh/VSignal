# Phase 4B-2 — Controlled Demo Auto Trading (owner authorization, 24 Nov 2026)

OFFLINE DEVELOPMENT ONLY: no live Demo order, send-enabled EA activation, live
monitoring session, deployment or merge. Baseline main `0ef45005`.

Goal: make the existing Demo Auto Trading manageable by the authenticated owner
through the canonical Gold Monitor UI and local session infrastructure, reusing
the existing web, engine, scheduler, device-bound agent, execution ledger and Demo
bridge. Steps: fast gap assessment (DONE / PARTIAL / MISSING / NEEDS OWNER
DECISION with files and tests), implement only verified gaps with focused tests,
offline validation, phase documentation, one focused PR. Kill ON, execution
DISABLED and no Demo authorization at completion. Monex-Demo only; StarEA,
send gates, mobile push, VPS, 24/7 monitoring and new strategies out of scope.
