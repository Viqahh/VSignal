# Performance interactive release boundary

**Status: PUBLICATION BLOCKED.** The private `/performance` dashboard can select A12's four historical target populations and eight separately published dimensions. Its loopback reader uses the accepted sealed A10B5 report. This does not authorize those cells on a public website.

| Scope | Exact cells permitted today | Reader |
| --- | --- | --- |
| Private local dashboard | A12 rows returned for one selected population and one selected dimension at a time | Restricted A12 server loader |
| A13B proposed first public release | `risk-v0.3/TP1` × `asset_class` × `CRYPTO`, with only the A13B listed paired rates, counts, window, warnings and non-sensitive provenance | Finite A13C artifact reader, currently disabled without an approved manifest |
| Public instrument/timeframe expansion | **None approved** | No reader or dynamic public query is authorized |
| Public forward or Trading Win Rate | **None approved** | Unavailable |

For a future instrument **or** timeframe release, the approval record must enumerate every exact `(population, dimension, key, field)` cell and the immutable artifact hash. No wildcard, live filter, instrument × timeframe intersection, or implicit inheritance from this private UI is acceptable. Review each row's sample and suppression, omitted-cell complements, overlapping partitions and totals, rare cohorts, prior releases, and release-to-release subtraction. The product and security owners must approve the exact wording and finite cells after verified derived-data display rights. A13C must reject any cell or field outside that manifest and fail closed on missing, corrupt or revoked artifacts. The protected A12 endpoint remains private. See A13B and A13C for the existing approval sequence and rollback requirements.

The private dashboard's TP Hit Rate is a historical simulated TP-vs-SL outcome, paired with Resolution Rate and the row's denominator. Forward requires eligible observed A11/A12 evidence. Simulated Trade Win Rate requires independently validated execution and cost evidence and remains N/A.
