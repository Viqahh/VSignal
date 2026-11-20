# G3 — the reference price basis

Baseline `integration/am1c-auto-monitoring` @ fd9ea39. Offline only: no live
provider call, no order, no notification, no StarEA access.

## 1. What the reference basis actually is

**It is not established, and it cannot be established from the provider's
documentation.** That is the finding, not a gap in the search.

| Source | What it says about the price side |
|---|---|
| `app/cross_asset/twelve_data.py` (440 lines) | Nothing. The adapter documents date keying and closedness derivation and never mentions bid, ask or mid. |
| [Twelve Data `/time_series` docs](https://twelvedata.com/docs/market-data/time-series) | No price-side qualifier for forex or metals OHLC. |
| [Twelve Data forex page](https://twelvedata.com/forex) | Only sourcing: *"Currency data is sourced from well established commercial providers and large banks."* Sourcing is not a price side. |

So for `XAU/USD` the reference OHLC basis is **unproven**. No conversion is
invented, and no basis is assumed — least of all MID, which earlier notes in
this repository loosely attributed to the reference.

## 2. What the code did before this change

- **Broker side: declared and gated.** `chart_price_basis` is real evidence
  (`BID`, confirmed by the AM1E captures) and `broker_freshness` refuses when
  it differs from `policy.chart_price_basis`.
- **Reference side: a hardcoded literal.** `compare()` emitted
  `"price_basis": "UNSPECIFIED"` and applied **no basis gate at all**. It
  compared BID OHLC numerically against an undeclared-basis series and
  returned MISMATCH only when the absolute difference exceeded
  `max_price_delta`.

`max_price_delta` was therefore being asked to absorb an unknown systematic
offset as well as ordinary venue difference. No value for it was defensible,
not because the right number was unknown but because the quantity it covered
was undeclared.

## 3. The change

`ApprovedPolicy` gains one all-or-nothing field group, following the existing
pattern of `host_clock_proof_id` and `quote_policy_id` — an optional value
anchored by its own attestation:

```python
reference_price_basis: Literal["BID", "ASK", "MID", "LAST"] | None = None
reference_basis_proof_id: str | None
```

The `fixed_scope` validator refuses a basis without an attestation and an
attestation without a basis. A value outside the four is refused by the model,
so an unsupported basis never loads as a policy at all.

`compare()` now, **before any numeric work**:

| Condition | Outcome |
|---|---|
| `reference_price_basis` absent | `UNAVAILABLE`, `"Reference price basis undeclared in the approved policy"` |
| present but ≠ `evidence.chart_price_basis` | `UNAVAILABLE`, `"Reference price basis differs from the broker candle basis"` |
| present and equal | the existing comparison, unchanged |

and `details["reference"]["price_basis"]` reports the declared basis instead
of the literal.

Both reasons are distinct from `MISMATCH`, deliberately. A basis problem is
not prices disagreeing, so it must not arrive as a tolerance failure and must
not be silenceable by widening `max_price_delta` —
`test_widening_the_tolerance_cannot_turn_a_basis_problem_into_agreement`
pins exactly that.

**Nothing about the numeric tolerance or M15/H1 behaviour changed.** A policy
that declares a basis matching the broker's reaches the same comparison, with
the same `max_price_delta`, as before.

## 4. Monitoring authorization cannot trigger execution

Verified, in three independent places:

1. `auto_tick` is gated on `settings.auto_execute`, `settings.mode`, the kill
   switch, a connected broker and `settings.auto_timeframes` — all *execution*
   settings. An `ApprovedPolicy` and monitoring being ON appear in none of
   them. `test_automatic_execution_is_off_by_default_and_writes_nothing`.
2. `candidate()` refuses any cycle whose `verification` is not `VERIFIED`, so
   every basis refusal is `NOT_VERIFIED` and reaches no order.
   `test_a_reference_basis_refusal_reaches_no_order`.
3. `store.claim_auto` admits one attempt per (timeframe, bar), so even a
   verified cycle cannot be acted on twice.

## 5. Verification

| Suite | Result |
|---|---|
| `tests/local_gold` + `tests/platform` | **553 passed** |
| of which new: `tests/local_gold/test_reference_basis.py` | 9 |
| of which new: `test_a_reference_basis_refusal_reaches_no_order` | 1 |

No comparison policy was configured outside the tests, so no provider call
could occur.

## 6. The exact evidence G3 still needs

G3 remains **NOT GRANTED**, and this change does not advance it. To grant it
the owner needs, specifically:

1. **A written statement of the XAUUSD reference series' price basis** from
   Twelve Data — a support answer, a contract term or a documentation page
   that names bid, ask or mid for forex/metals `/time_series` OHLC. The public
   documentation does not contain one.
2. **An attestation id** recording that statement, for
   `reference_basis_proof_id`.
3. If the answer is anything other than `BID`, the comparison stays closed by
   design. A cross-basis comparison would then need either a different
   reference whose basis is `BID`, or an approved, evidenced conversion —
   which this change deliberately does not invent, because the spread at each
   of the four OHLC moments is not captured, only the spread of the current
   tick.
4. The rest of G3 as before: dated UTC/DST rule, host-clock proof, source
   rights, bounds and tolerance.

Also still NOT GRANTED and untouched here: G4 (quote/spread policy), G5
(device binding), G6 (one authorized monitoring window), G7 (handset send),
D4/D4a (dated session calendar) and D5 (monitoring bounds).
