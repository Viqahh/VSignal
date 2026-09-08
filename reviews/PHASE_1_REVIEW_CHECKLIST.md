# VSignal — Phase 1 Review Checklist

Use this after Claude Code completes Phase 1.

## Scope

- [ ] No Binance integration
- [ ] No indicator logic
- [ ] No signal logic
- [ ] No risk engine
- [ ] No ML
- [ ] No LLM integration
- [ ] No chart vision
- [ ] No auth/payment/deployment

## Web

- [ ] Next.js app starts
- [ ] TypeScript enabled
- [ ] App Router used
- [ ] Minimal VSignal page only
- [ ] Lint passes
- [ ] Typecheck passes
- [ ] Build passes

## Engine

- [ ] FastAPI app imports
- [ ] `/health` works
- [ ] Health response is deterministic
- [ ] pytest configured
- [ ] Tests pass

## Configuration

- [ ] PostgreSQL config exists
- [ ] `.env.example` exists
- [ ] No secrets committed
- [ ] No unnecessary API-key variables

## CI

- [ ] GitHub Actions exists
- [ ] Web checks included
- [ ] Engine tests included
- [ ] No deployment workflow

## Simplicity

- [ ] No speculative abstraction
- [ ] No unnecessary dependencies
- [ ] No empty future-phase architecture
- [ ] No premature microservices
- [ ] No unnecessary Redis/queue/event bus

## Final decision

- [ ] PASS — ready for Phase 2
- [ ] FIX REQUIRED
