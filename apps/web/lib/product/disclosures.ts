/**
 * Mandatory, non-optional safety disclosures. These are required product
 * copy, never a dismissible tooltip/settings/first-use modal -- see
 * docs/A4_PRODUCT_FRONTEND.md.
 */

export const TECHNICAL_ANALYSIS_DISCLOSURE =
  "Analisis teknikal ini dihitung secara deterministik dari data pasar " +
  "dan indikator. Ini bukan jaminan hasil atau probabilitas keuntungan.";

export const AI_EXPLANATION_DISCLOSURE =
  "Penjelasan AI merangkum data dan hasil analisis yang tersedia. " +
  "AI tidak mengubah nilai pasar, level risiko, atau menghasilkan " +
  "jaminan prediksi.";

export const RISK_SCENARIO_DISCLOSURE =
  "Skenario risiko ini dihasilkan secara otomatis dari mesin aturan " +
  "risk-v0.1 dan bukan target keuntungan yang tervalidasi.";

export const CHART_REVIEW_DISCLOSURE =
  "Pembacaan chart dari gambar dapat memiliki keterbatasan. " +
  "Data pasar backend tetap menjadi sumber angka utama.";

/**
 * A9C (D128): the mandatory Signal AI demo disclosure. Always visible on
 * `/signal-ai`, never dismissible. It states explicitly that Signal
 * Strength is not a win probability and that historical accuracy/win-rate
 * evaluation is a separate, not-yet-delivered concern (A10+), so the
 * supervisor demo can never be read as a validated performance claim.
 */
export const SIGNAL_AI_DISCLOSURE =
  "VSignal adalah decision-support system. Signal dan Signal Strength " +
  "bukan jaminan profit atau probabilitas kemenangan. Evaluasi historis " +
  "akurasi/win rate dipisahkan dari analisis live.";

/**
 * A9C (D128): shown wherever Signal Strength itself is rendered, so the
 * number is never read as a probability even out of context.
 */
export const SIGNAL_STRENGTH_DISCLOSURE =
  "Signal Strength bukan probabilitas kemenangan.";

export const SCANNER_DISCLOSURE =
  "Daftar ini menampilkan kondisi pasar yang memenuhi kriteria teknikal " +
  "tertentu, bukan sinyal yang tervalidasi atau rekomendasi keuntungan.";
