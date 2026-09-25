/**
 * Centralized user-copy mapping layer. Backend machine codes are never
 * rendered verbatim to the user -- every stable code maps here to safe,
 * honest Indonesian copy. An unknown/future code falls back to a
 * readable, non-crashing rendering rather than breaking the UI.
 */

import type { DirectionValue } from "../contracts/analysis";
import type { ExplanationStatus, ExplanationReasonCode } from "../contracts/explanation";
import type {
  ChartReviewResult,
  ChartReviewStatus,
  ReconciliationClassification,
} from "../contracts/chartReview";

export function readableCode(code: string): string {
  return code
    .toLowerCase()
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export const DIRECTION_LABEL: Record<DirectionValue, string> = {
  BUY: "BUY",
  SELL: "SELL",
  NO_TRADE: "NO_TRADE",
};

/** Backend `quality_notes` / `SignalDecision.quality_reasons` stable codes. */
const QUALITY_NOTE_COPY: Record<string, string> = {
  FEATURES_NOT_READY: "Riwayat data belum cukup untuk menghitung indikator.",
  SCORE_BELOW_BUY_SELL_THRESHOLD: "Skor teknikal belum melewati ambang BUY/SELL.",
  RSI_EXTREME_REDUCED_CANDIDATE: "RSI berada pada level ekstrem sehingga kandidat dikurangi.",
};

export function qualityNoteCopy(code: string): string {
  // A NEWS decision carries its stable NEWS reason codes (e.g.
  // NO_FRESH_RELEVANT_NEWS) in `quality_reasons`, so fall back to the NEWS
  // copy map before the generic readable-code rendering -- a backend machine
  // code must never reach the user verbatim.
  return QUALITY_NOTE_COPY[code] ?? NEWS_STATE_COPY[code] ?? readableCode(code);
}

/** Backend `risk_reasons` stable codes (`services/engine/app/risk/models.py`). */
const RISK_REASON_COPY: Record<string, string> = {
  SIGNAL_NOT_DIRECTIONAL: "Technical Bias tidak searah (NO_TRADE), sehingga rencana risiko tidak dibuat.",
  ATR_TOO_SMALL: "Volatilitas (ATR) terlalu kecil untuk menghitung stop yang wajar.",
  STOP_TOO_WIDE: "Jarak stop yang dihitung terlalu lebar dari batas maksimum yang diizinkan.",
};

export function riskReasonCopy(code: string): string {
  return RISK_REASON_COPY[code] ?? readableCode(code);
}

export const EXPLANATION_REASON_COPY: Record<ExplanationReasonCode, { title: string; body: string }> = {
  PROVIDER_UNAVAILABLE: {
    title: "Penjelasan AI sedang tidak tersedia.",
    body: "Analisis teknikal tetap dapat digunakan.",
  },
  CONTEXT_UNAVAILABLE: {
    title: "Penjelasan AI tidak tersedia untuk snapshot ini.",
    body: "Analisis deterministik tetap tersedia.",
  },
  TIMEOUT: {
    title: "Penjelasan AI memerlukan waktu terlalu lama.",
    body: "Coba lagi jika diperlukan.",
  },
  INVALID_RESPONSE: {
    title: "Respons AI tidak lolos validasi format.",
    body: "Coba lagi jika diperlukan.",
  },
  GROUNDING_FAILURE: {
    title: "Respons AI tidak lolos validasi terhadap data analisis.",
    body: "Coba lagi jika diperlukan.",
  },
  PROVIDER_ERROR: {
    title: "Provider AI sedang mengalami gangguan.",
    body: "Coba lagi jika diperlukan.",
  },
  RATE_LIMITED: {
    title: "Layanan AI sedang mencapai batas penggunaan.",
    body: "Coba lagi beberapa saat.",
  },
  TRANSIENT: {
    title: "Layanan AI sedang lambat atau sementara tidak tersedia.",
    body: "Coba lagi beberapa saat.",
  },
  AUTH_CONFIG: {
    title: "Layanan AI belum tersedia karena konfigurasi provider.",
    body: "Analisis deterministik tetap dapat digunakan.",
  },
};

export function explanationStatusHeadline(status: ExplanationStatus): string {
  if (status === "AVAILABLE") return "Penjelasan AI tersedia.";
  return "Penjelasan AI tidak tersedia saat ini.";
}

export const RECONCILIATION_COPY: Record<ReconciliationClassification, string> = {
  MATCH: "Tidak ada konflik yang terdeteksi pada pemeriksaan yang tersedia.",
  SYMBOL_MISMATCH:
    "Simbol pada chart tampak berbeda dari simbol yang dipilih. Periksa kembali chart Anda.",
  TIMEFRAME_MISMATCH: "Timeframe pada chart tampak berbeda dari timeframe yang dipilih.",
  STALE_CHART: "Chart ini tampak lebih lama dibandingkan data pasar terbaru.",
  UNREADABLE_CHART: "AI tidak dapat membaca chart ini dengan jelas. Coba unggah gambar yang lebih jelas.",
  MISSING_CONTEXT: "Informasi pada chart tidak cukup untuk dicocokkan dengan data pasar.",
  DATA_CONFLICT: "Pembacaan chart tidak sesuai dengan data pasar backend saat ini.",
};

export const CHART_STATUS_COPY: Record<Exclude<ChartReviewStatus, "AVAILABLE">, string> = {
  UNAVAILABLE: "AI Chart Review sedang tidak tersedia. Data pasar backend tetap ditampilkan.",
  TIMEOUT: "Pembacaan chart oleh AI memerlukan waktu terlalu lama. Coba lagi.",
  INVALID_RESPONSE: "Respons AI tidak lolos validasi format.",
  PROVIDER_ERROR: "Provider AI Chart Review sedang mengalami gangguan.",
};

export function chartStatusCopy(result: ChartReviewResult): string {
  if (result.status === "AVAILABLE") return "Pembacaan chart AI tersedia.";
  if (result.failure_code === "RATE_LIMITED") {
    return "Layanan AI sedang mencapai batas penggunaan. Coba lagi beberapa saat.";
  }
  if (result.failure_code === "TIMEOUT" || result.failure_code === "TRANSIENT") {
    return "Layanan AI sedang lambat atau sementara tidak tersedia.";
  }
  if (result.failure_code === "AUTH_CONFIG") {
    return "Layanan AI belum tersedia karena konfigurasi provider.";
  }
  return CHART_STATUS_COPY[result.status];
}

/** Stable backend/BFF error codes -> safe Indonesian UI copy (§23). */
const ANALYSIS_ERROR_COPY: Record<string, string> = {
  UNSUPPORTED_SYMBOL: "Pilihan pasar tidak didukung.",
  UNSUPPORTED_TIMEFRAME: "Pilihan pasar tidak didukung.",
  MARKET_DATA_INVALID: "Data pasar sedang tidak tersedia. Coba lagi.",
  MARKET_DATA_UNAVAILABLE: "Data pasar sedang tidak tersedia. Coba lagi.",
  MARKET_DATA_STALE: "Data pasar sedang tidak tersedia. Coba lagi.",
  PROVIDER_RATE_LIMITED: "Data pasar sedang tidak tersedia. Coba lagi.",
  EMPTY_MARKET_DATA: "Data pasar sedang tidak tersedia. Coba lagi.",
  INSUFFICIENT_FEATURE_HISTORY: "Data belum cukup untuk menghitung analisis saat ini.",
  INVALID_MARKET_DATA: "Data pasar sedang tidak tersedia. Coba lagi.",
  ENGINE_UPSTREAM_TIMEOUT: "Permintaan memerlukan waktu terlalu lama. Coba lagi.",
  ENGINE_UPSTREAM_ERROR: "Analisis belum dapat dimuat.",
};

export function analysisErrorCopy(code: string | undefined): string {
  if (!code) return "Analisis belum dapat dimuat.";
  return ANALYSIS_ERROR_COPY[code] ?? "Analisis belum dapat dimuat.";
}

/** Chart-upload stable codes -> safe Indonesian UI copy. */
const CHART_UPLOAD_ERROR_COPY: Record<string, string> = {
  UNSUPPORTED_IMAGE_MEDIA_TYPE: "Format gambar tidak didukung. Gunakan PNG, JPG, atau WEBP.",
  IMAGE_TOO_LARGE: "Ukuran gambar melebihi batas maksimum 8 MB.",
  EMPTY_IMAGE: "File gambar kosong.",
  INVALID_IMAGE_CONTENT: "Isi file tidak sesuai dengan format gambar yang dipilih.",
  INVALID_CONTENT_LENGTH: "Permintaan tidak valid. Coba unggah ulang.",
  CROSS_ASSET_ANALYSIS_UNAVAILABLE:
    "OHLC terverifikasi belum tersedia untuk market dan timeframe ini.",
  CROSS_ASSET_PROVIDER_NOT_AVAILABLE:
    "Provider market belum dikonfigurasi untuk Review Chart.",
  CROSS_ASSET_STALE_DATA:
    "Data pasar terbaru sudah terlalu lama untuk direview. Coba lagi setelah data diperbarui.",
  CROSS_ASSET_DATA_UNAVAILABLE:
    "Data pasar sedang tidak tersedia. Coba lagi sebentar lagi.",
  CROSS_ASSET_RATE_LIMITED:
    "Batas permintaan provider sedang tercapai. Coba lagi nanti.",
  CROSS_ASSET_INSUFFICIENT_HISTORY:
    "Riwayat OHLC belum cukup untuk Review Chart.",
  ENGINE_UPSTREAM_ERROR: "Chart belum dapat diproses.",
  ENGINE_UPSTREAM_TIMEOUT: "Permintaan memerlukan waktu terlalu lama. Coba lagi.",
};

export function chartUploadErrorCopy(code: string | undefined): string {
  if (!code) return "Chart belum dapat diproses.";
  return CHART_UPLOAD_ERROR_COPY[code] ?? "Chart belum dapat diproses.";
}

/** A6 frozen v0.1 scanner condition -> safe Indonesian UI copy. Never an
 * affirmative/ranking claim ("Strong Buy"/"Best Opportunity"). */
export const SCANNER_CONDITION_COPY: Record<string, string> = {
  TECHNICAL_BIAS_BUY: "Technical Bias: BUY",
  TECHNICAL_BIAS_SELL: "Technical Bias: SELL",
  BREAKOUT_HIGH20: "Breakout struktur 20-bar terdeteksi",
  BREAKDOWN_LOW20: "Breakdown struktur 20-bar terdeteksi",
};

export function scannerConditionCopy(code: string): string {
  return SCANNER_CONDITION_COPY[code] ?? readableCode(code);
}

/** A6 scanner item `unavailable_reason` -> safe Indonesian UI copy. */
const SCANNER_UNAVAILABLE_REASON_COPY: Record<string, string> = {
  MARKET_DATA_UNAVAILABLE: "Data pasar belum tersedia untuk snapshot scanner ini.",
  INSUFFICIENT_HISTORY: "Riwayat data belum cukup untuk snapshot scanner ini.",
  INVALID_MARKET_DATA: "Data pasar belum tersedia untuk snapshot scanner ini.",
  SCANNER_ITEM_ERROR: "Data pasar belum tersedia untuk snapshot scanner ini.",
};

export function scannerUnavailableReasonCopy(code: string | null): string {
  if (!code) return "Data pasar belum tersedia untuk snapshot scanner ini.";
  return SCANNER_UNAVAILABLE_REASON_COPY[code] ?? "Data pasar belum tersedia untuk snapshot scanner ini.";
}

/** Stable backend/BFF error codes for the scanner endpoint -> safe copy. */
const SCANNER_ERROR_COPY: Record<string, string> = {
  UNSUPPORTED_TIMEFRAME: "Timeframe tidak didukung.",
  ENGINE_UPSTREAM_TIMEOUT: "Permintaan memerlukan waktu terlalu lama. Coba lagi.",
  ENGINE_UPSTREAM_ERROR: "Scanner sedang tidak tersedia. Coba lagi.",
};

export function scannerErrorCopy(code: string | undefined): string {
  if (!code) return "Scanner sedang tidak tersedia. Coba lagi.";
  return SCANNER_ERROR_COPY[code] ?? "Scanner sedang tidak tersedia. Coba lagi.";
}

// --------------------------------------------------------------------------- #
// A9C (D128) v3 multi-strategy Signal AI demo
// --------------------------------------------------------------------------- #

/** Accepted `AutoSelectionReason` codes -> safe Indonesian copy. Describes
 * only *why this family was routed*, never an expected outcome. */
const AUTO_SELECTION_REASON_COPY: Record<string, string> = {
  NEWS_ELIGIBLE:
    "Terdapat berita relevan yang cukup baru dan sudah terkonfirmasi reaksi pasarnya.",
  BREAKOUT_REGIME: "Kondisi pasar menunjukkan karakteristik breakout.",
  TREND_FOLLOWING_REGIME: "Kondisi pasar menunjukkan karakteristik tren.",
  MEAN_REVERSION_REGIME: "Kondisi pasar menunjukkan karakteristik mean reversion.",
  SYSTEMATIC_QUANT_FALLBACK:
    "Tidak ada regime spesifik yang terpenuhi, sehingga aturan systematic quant dipakai.",
};

export function autoSelectionReasonCopy(code: string): string {
  return AUTO_SELECTION_REASON_COPY[code] ?? readableCode(code);
}

/** Accepted NEWS unavailable/degradation codes (`app.multi_strategy.news`)
 * -> safe Indonesian copy. A degradation is an honest "tidak tersedia"
 * state, never a silent fallback presented as a result. */
const NEWS_STATE_COPY: Record<string, string> = {
  NO_FRESH_RELEVANT_NEWS: "Tidak ada berita relevan yang cukup baru untuk simbol ini.",
  NEWS_AWAITING_POST_PUBLICATION_CANDLE:
    "Berita ditemukan, tetapi candle setelah waktu publikasi belum tersedia untuk konfirmasi reaksi pasar.",
  INSUFFICIENT_NEWS_REACTION_HISTORY:
    "Riwayat candle belum cukup untuk menghitung reaksi pasar setelah berita.",
  NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION:
    "Berita ditemukan, tetapi reaksi pasar belum cukup untuk mengonfirmasi arah.",
  NEWS_PROVIDER_NOT_CONFIGURED: "Penyedia berita belum dikonfigurasi di server.",
  NEWS_PROVIDER_RATE_LIMITED: "Penyedia berita sedang membatasi jumlah permintaan.",
  NEWS_PROVIDER_UNAVAILABLE: "Penyedia berita sedang tidak dapat dihubungi.",
  NEWS_PROVIDER_INVALID_RESPONSE: "Respons penyedia berita tidak dapat diproses.",
};

export function newsStateCopy(code: string): string {
  return NEWS_STATE_COPY[code] ?? readableCode(code);
}

/** Accepted `RiskScenarioStatusV3` -> safe Indonesian copy. */
const RISK_SCENARIO_V3_STATUS_COPY: Record<string, string> = {
  UNAVAILABLE_NO_REFERENCE_ENTRY:
    "Skenario risiko tidak dibuat karena harga entry acuan yang otoritatif belum tersedia. Harga penutupan candle tidak pernah dipakai sebagai pengganti.",
  UNAVAILABLE_STRATEGY:
    "Skenario risiko tidak dibuat karena analisis strategi untuk permintaan ini tidak tersedia.",
};

export function riskScenarioV3StatusCopy(code: string): string {
  return RISK_SCENARIO_V3_STATUS_COPY[code] ?? readableCode(code);
}

/** v3 BFF/engine error codes -> safe Indonesian copy. */
const ANALYSIS_V3_ERROR_COPY: Record<string, string> = {
  UNSUPPORTED_SYMBOL: "Simbol tidak didukung.",
  UNSUPPORTED_TIMEFRAME: "Timeframe tidak didukung.",
  UNSUPPORTED_TRADING_STYLE: "Trading style tidak didukung.",
  UNSUPPORTED_STRATEGY_FAMILY: "Strategy tidak didukung.",
  EMPTY_MARKET_DATA: "Data pasar belum tersedia. Coba lagi sebentar lagi.",
  INSUFFICIENT_FEATURE_HISTORY:
    "Riwayat data pasar belum cukup untuk timeframe ini. Coba timeframe lain.",
  INVALID_MARKET_DATA: "Data pasar dari penyedia tidak valid.",
  MISALIGNED_ANALYSIS_INPUT: "Analisis belum dapat dimuat.",
  ENGINE_UPSTREAM_TIMEOUT: "Permintaan memerlukan waktu terlalu lama. Coba lagi.",
  ENGINE_UPSTREAM_ERROR: "Analisis belum dapat dimuat.",
};

export function analysisV3ErrorCopy(code: string | undefined): string {
  if (!code) return "Analisis belum dapat dimuat.";
  return ANALYSIS_V3_ERROR_COPY[code] ?? "Analisis belum dapat dimuat.";
}

/** Dedicated cross-asset failures, shared by Quick Analisis and Signal AI. */
const CROSS_ASSET_ERROR_COPY: Record<string, string> = {
  CROSS_ASSET_ANALYSIS_UNAVAILABLE:
    "Data analisis terverifikasi belum tersedia untuk instrumen ini.",
  CROSS_ASSET_STALE_DATA:
    "Data pasar terbaru sudah terlalu lama untuk analisis. Coba lagi setelah data diperbarui.",
  CROSS_ASSET_INSUFFICIENT_HISTORY:
    "Riwayat data belum cukup untuk menghitung analisis saat ini.",
  CROSS_ASSET_PROVIDER_NOT_AVAILABLE:
    "Provider sudah dipetakan, tetapi runtime production belum aktif.",
  CROSS_ASSET_DATA_UNAVAILABLE:
    "Data provider sedang tidak tersedia. Coba lagi sebentar lagi.",
  CROSS_ASSET_RATE_LIMITED:
    "Provider sedang membatasi permintaan. Coba lagi sebentar lagi.",
  CROSS_ASSET_ENTITLEMENT_UNAVAILABLE:
    "Data ini tidak tersedia pada akses provider yang digunakan.",
  CROSS_ASSET_DATA_INVALID: "Data provider tidak lolos validasi.",
  CROSS_ASSET_INVALID_HISTORY: "Data pasar tidak lolos validasi analisis.",
  ENGINE_UPSTREAM_TIMEOUT: "Permintaan memerlukan waktu terlalu lama. Coba lagi.",
  ENGINE_UPSTREAM_ERROR: "Analisis belum dapat dimuat.",
};

export function crossAssetErrorCopy(code: string | undefined): string {
  if (!code) return "Analisis belum dapat dimuat.";
  return CROSS_ASSET_ERROR_COPY[code] ?? "Analisis belum dapat dimuat.";
}
