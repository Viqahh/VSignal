# VSignal Product UX Content Guide (Track A0)

**Status: A0 — DONE / ACCEPTED.** This copy is now shipped, verbatim, in
**A4 — Full Product Frontend** (`apps/web/lib/product/disclosures.ts`/
`copy.ts`, implementation complete, **REVIEW_PENDING**, D95) — every
mandatory disclosure in §2.1-§2.4 and every reconciliation-classification
copy in §3 is rendered exactly as written here, with a copy-regression
test (`apps/web/tests/unit/copyRegression.test.ts`) proving the forbidden
affirmative labels in §1's "Never call it" column never appear in shipped
UI source. See `docs/A4_PRODUCT_FRONTEND.md` for the frontend
implementation. See
[`docs/PRODUCT_DECISION_SUPPORT_SPEC.md`](PRODUCT_DECISION_SUPPORT_SPEC.md)
for the terminology this copy must stay consistent with.

---

## 1. User-facing terminology (English reference / UI label source)

| Backend concept | User-facing label | Never call it |
|---|---|---|
| `signals/` `direction` (BUY/SELL/NO_TRADE) | Technical Bias | Signal, Prediction, Recommendation |
| `signals/` `technical_score` | Technical Score | — |
| `signals/` `signal_strength` | Signal Strength | Confidence, Win Probability, Probability of Profit |
| `signals/` `confidence` (always `null`) | *(not displayed while null)* | Confidence |
| `signals/` `contributions` | Rule Contributions | — |
| `signals/` `quality_reasons` | Quality Notes | Invalidation Conditions (reserved for actual risk-scenario invalidation — see below) |
| `risk/` system scenario (entry/stop/TP1-3, invalidation = the stop price/condition) | System Scenario / Invalidation Conditions | Prediction, Guaranteed Target |
| Future AI text output | AI Explanation / AI Summary | AI Prediction, AI Confidence |
| Future chart AI output | AI Chart Review | AI Prediction |
| Old "Analisa Sendiri" | Technical Analysis / Market Analysis | — |
| Old "Analisa Chart" | AI Chart Review | — |
| Old "Signal Harian" | Daily Market Scanner / Watchlist | Signal Feed, Profitable Signals |
| Old "Riwayat" | Analysis History / Journal | — |

## 2. Disclosure copy (Indonesian, primary market)

### 2.1 Technical-analysis disclosure

Shown wherever a Technical Bias value is displayed (Module 2).

> **Analisis teknikal ini dihitung secara deterministik dari data pasar dan
> indikator. Ini bukan jaminan hasil atau probabilitas keuntungan.**

English reference (not the shipped copy — for reviewer clarity): "This
technical analysis is calculated deterministically from market data and
indicators. It is not a guarantee of outcome or a probability of profit."

### 2.2 AI Explanation disclosure

Shown wherever AI Explanation output is displayed (Module 4).

> **Penjelasan AI merangkum data dan hasil analisis yang tersedia. AI tidak
> mengubah nilai pasar, level risiko, atau menghasilkan jaminan prediksi.**

English reference: "AI explanation summarizes the available data and
analysis results. AI does not change market values or risk levels, and does
not produce a guaranteed prediction."

### 2.3 Chart-review disclosure

Shown wherever AI Chart Review output is displayed (Module 5).

> **Pembacaan chart dari gambar dapat memiliki keterbatasan. Data pasar
> backend tetap menjadi sumber angka utama.**

English reference: "Chart reading from an uploaded image may have
limitations. Backend market data remains the primary source of numbers."

### 2.4 System risk scenario disclosure

Shown wherever a system-generated risk scenario (entry/stop/TP1-3) is
displayed (Module 3, system-generated half).

> **Skenario risiko ini dihasilkan secara otomatis dari mesin aturan
> `risk-v0.1` dan bukan target keuntungan yang tervalidasi.**

English reference: "This risk scenario is generated automatically by the
`risk-v0.1` rule engine and is not a validated profit target."

### 2.5 Daily Scanner / Watchlist disclosure

Shown on the Daily Market Scanner / Watchlist surface (Module 6 / A6,
implemented per D103, `REVIEW_PENDING`) — renders unconditionally with
every scanner result, never tooltip-only or first-use-modal-only.

> **Daftar ini menampilkan kondisi pasar yang memenuhi kriteria teknikal
> tertentu, bukan sinyal yang tervalidasi atau rekomendasi keuntungan.**

English reference: "This list shows market conditions that meet certain
technical criteria — it is not a validated signal or a profit
recommendation."

## 3. Mismatch / fallback copy (Chart Review, illustrative)

| Reconciliation classification | User-facing copy (Indonesian) |
|---|---|
| `SYMBOL_MISMATCH` | Simbol pada chart tampak berbeda dari simbol yang dipilih. Periksa kembali chart Anda. |
| `TIMEFRAME_MISMATCH` | Timeframe pada chart tampak berbeda dari timeframe yang dipilih. |
| `STALE_CHART` | Chart ini tampak lebih lama dibandingkan data pasar terbaru. |
| `UNREADABLE_CHART` | AI tidak dapat membaca chart ini dengan jelas. Coba unggah gambar yang lebih jelas. |
| `MISSING_CONTEXT` | Informasi pada chart tidak cukup untuk dicocokkan dengan data pasar. |
| `DATA_CONFLICT` | Pembacaan chart tidak sesuai dengan data pasar backend saat ini. |

## 4. AI unavailable copy (illustrative)

> **Penjelasan AI sedang tidak tersedia. Analisis teknikal dan skenario
> risiko di bawah tetap berlaku.**

English reference: "AI explanation is currently unavailable. The technical
analysis and risk scenario below remain valid."

## 5. Style rules for future copywriting (A1+)

1. **Do not use "jaminan," "pasti," "profit tervalidasi," or equivalent
   language as an affirmative/promotional claim** (e.g. never "sinyal ini
   pasti profit," never "jaminan keuntungan"). **These words may still
   appear in negative safety/disclosure copy that explicitly denies
   certainty or a guarantee** — §2.1's "bukan jaminan hasil" and §2.2's
   "tidak ... menghasilkan jaminan prediksi" are required disclosures, not
   violations of this rule, because both deny a guarantee rather than
   asserting one. The rule is semantic (no promotional use of these words),
   not a literal word-ban — it does not contradict the mandatory
   disclosures in §2.
2. Every screen that shows a Technical Bias or a system risk scenario must
   show its corresponding disclosure (§2.1/§2.4) at least once per view —
   not just in a one-time onboarding modal.
3. AI-generated text is never styled or positioned to look more prominent
   than the deterministic Technical Bias / Risk Scenario sections it
   accompanies (`docs/PRODUCT_ARCHITECTURE.md` §8, UX hierarchy F/G after
   A–D).
4. Refine exact wording during A1/A4 implementation and localization
   review — the copy above states required intent and meaning, not
   necessarily final, reviewed-for-tone production strings.

## 6. A5 History / Journal copy (D99 implementation, DONE / ACCEPTED D102)

Shipped verbatim in `apps/web` (`components/history/`, `app/history/`).
Preferred terms, consistent with §1's "Analysis History / Journal"
renaming of the old "Riwayat":

| Label | Where shown |
|---|---|
| Riwayat Analisis | `/history` page title |
| Snapshot Historis | Historical Analysis/Explanation/Chart Review detail — labels the surface as a saved snapshot, never live/current data |
| Catatan Jurnal | Journal note section on `/history/[id]` |
| Simpan ke Riwayat | Manual save action (idle state) — never auto-saved |
| Menyimpan... | Save action, in flight |
| Tersimpan di Riwayat | Save action, succeeded |
| Riwayat belum dapat disimpan. Coba Lagi | Save action, failed — never implies the Analysis/Chart Review result itself failed |
| Penyimpanan riwayat sedang tidak tersedia. | Save disabled — no capture token available (signing configuration unavailable) |
| Muat lebih banyak | Keyset "load more" pagination action |
| Belum ada analisis yang disimpan. | Empty history list |
| Riwayat sedang tidak tersedia. | History list/detail unavailable (DB/session failure) |
| Catatan ini berubah sejak terakhir dimuat. Muat ulang catatan terbaru sebelum menyimpan lagi. | Journal note optimistic-concurrency conflict — never silently overwrites a newer revision |

**Anonymous-session transparency (mandatory, verbatim intent):**

> **Riwayat ini tersimpan untuk browser ini dan belum terhubung ke akun.
> Sinkronisasi lintas perangkat akan tersedia setelah sistem akun
> ditambahkan.**

This copy must never be replaced with language implying a real account
exists — specifically never **"Akun saya"** or **"Riwayat akun"** (see
`docs/A5_HISTORY_JOURNAL.md`'s owner-isolation non-claim). A5's anonymous
browser-scoped session is not real account authentication; the copy must
say so honestly rather than implying permanent cross-device identity.

Existing rules unchanged and still apply: `Signal Strength` is never
relabeled `Confidence` inside a historical record either; no
profitability/prediction claim is added anywhere in History/Journal
copy; the §2 mandatory disclosures still render on a historical
Analysis/Explanation/Chart Review detail exactly as they do on a live
result.
