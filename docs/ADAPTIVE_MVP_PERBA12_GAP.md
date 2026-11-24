# Peraturan Bappebti No. 12 Tahun 2022 — gap assessment

Engineering reading, **not legal advice and not a compliance claim**. Source: official PDF text
(bappebti.go.id `sk_kep_kepala_bappebti_2022_09_01_syumo0en_id.pdf`, read 24 Nov 2026 by text
extraction; the annex forms were only skimmed), in force 2 Sep 2022 (Pasal 12).

## Scope

- **Who it binds:** a *Penasihat Berjangka* advises others for compensation (Pasal 1 angka 1);
  offering or giving EA advice requires Kepala Bappebti approval (Pasal 2(3), 4(1)).
- **Own use:** Pasal 9(3) says risk from an EA a customer developed for themself is that customer's
  personal responsibility. Pasal 9(1)-(2) still makes the broker (*Pialang*) deliver a disclosure
  statement which the EA-using customer completes, reads aloud on video and sends to the broker.
- VSignal's current state (one owner, own Demo account, no fee) looks like the Pasal 9(3) case. The
  text does not say Demo use is exempt. **Owner/counsel must confirm**, and must confirm before any
  live account or other user. The platform supports several accounts and registration: offering it
  to anyone else would raise Pasal 2(3)/4.
- **Regulator:** PP 49/2024 moved digital assets and securities/FX-based derivatives to OJK and BI
  (10 Jan 2025). Whether spot-gold (loco London) SPA contracts and Perba 12/2022 stay with Bappebti,
  and whether it was amended by Nov 2026, was **not established**. Unresolved.

## Requirement by article

| Article | Requirement | VSignal | Gap |
|---|---|---|---|
| 1(4), 3(1) | Automated tool built on algorithm and client needs; monitors, calculates, places reasonable trades, manages risk | Same kind of function | Classification to be confirmed |
| 2(3), 4(1) | Only an approved Penasihat Berjangka may offer/give it | Not approved; not offered | Blocks offering to others |
| 3(2), 5(7)e | Aid only; user's responsibility | Page states no profit guarantee | No signed acknowledgement |
| 4(2)a-f | Licence, exchange-recommended app, developer contract, customer division, extra paid-up capital Rp1 billion, track record | None | Open (only if offered) |
| 4(3)a | Open/close | Yes (Demo, session-bound) | - |
| 4(3)b | Change stop loss and target | **No**: EA cannot modify | Gap |
| 4(3)c-d | Technical analysis; statistics | Yes | - |
| 4(3)e | Alerts | Outbox only, no delivery | Partial |
| 4(3)f | Runs 24 h/day | **No**: sessions <= 90 min by design | Gap (deliberate safety) |
| 4(3)g-h | Runs only its instructions; does not disturb the trading system | Gates, intents, kill switch; no exchange test | Unverified |
| 4(3)i | Backtest reporting net profit, growth, drawdown | Yes, research report | Not exchange-verified |
| 4(3)j | Multi-pair, multi-strategy | **No**: gold, one strategy | Gap |
| 4(3)k-m | Usable, upgradeable; installer and source supplied | Source yes; private build | Partial |
| 4(3)n, 5(4)b | Manual: how it works, install, settings, contact | `ADAPTIVE_MVP_USER_GUIDE.md`; no contact desk | Partial |
| 4(4) | Exchange verification | None | Open |
| 5(1)-(2), 5(6) | Know the client; explain risk, algorithm, effective period | None | Open (only if offered) |
| 5(3)a, d | No certain/consistent/risk-free profit; nothing misleading | Research shows no strategy passed and losses plainly | Keep in UI review |
| 5(3)b, c, e, f | No holding funds, trading in client's name, profit share, MLM | None done; **automatic execution for another person could fall under (c)** | Blocks multi-user execution |
| 5(4)c-e | Algorithm transparency; ID/EN code; 5-year trade records | Documented, English; ledger has no retention policy and owner can clear it | Retention gap |
| 5(4)f, 5(5) | 24/7 support, education, after-sales, no-guarantee statement | Statement only | Open (only if offered) |
| 5(7)a | Client margin >= Rp50 million | Not checked | Open (only if offered) |
| 6, 7, 8 | Developer legality, client agreement, reports to Bappebti | None | Open (only if offered) |
| 9(1)-(2) | Broker disclosure statement and video | Not evidenced | **Owner to ask Monex** |
| 10, 11 | Online application; sanctions up to licence revocation | n/a | - |

## Update after review
- Pasal 4(3)i: backtest net profit and drawdown are reported, with corrected walk-forward notes; growth
  is portfolio return. Shadow results are a separate forward class. None is exchange-verified.
- Pasal 5(3)a/d: presets are labelled unvalidated for profit; four evidence classes are kept apart.
- Pasal 5(4)e: the shadow ledger is append-only, but the execution ledger still has no 5-year retention.

## Owner decisions needed

1. Ask Monex whether EA use on this account (Demo, later live) needs the Pasal 9 disclosure.
2. Confirm current regulator and amendments with counsel.
3. Keep registration closed and execution single-owner until then.
