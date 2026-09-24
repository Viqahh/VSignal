/**
 * Supervisor-facing cross-asset copy (D156, hardened D157), Indonesian.
 *
 * Three rules this copy exists to enforce:
 *
 * 1. The assets are NOT "coming soon". They are part of the official
 *    VSignal market universe today; only the signal calibration and, for
 *    some instruments, the data integration are pending.
 * 2. No performance language. There is no cross-asset win rate, accuracy,
 *    Signal Coverage or historical evidence, so none is implied.
 * 3. No connectivity claim (D157). `PROVIDER_CONFIGURED` says a provider
 *    is configured, not that data has ever been received -- the catalog
 *    makes no provider request, so the copy must not say "terhubung".
 */

/** Shown when Analyze is pressed on a cross-asset instrument. */
export const CROSS_ASSET_CALIBRATION_NOTICE =
  "Data analisis terverifikasi belum tersedia untuk instrumen ini.";

export const CROSS_ASSET_DATA_STATUS_LABEL = {
  PROVIDER_CONFIGURED: "Penyedia data sudah dikonfigurasi",
} as const;

export function crossAssetProviderStatusLabel(
  provider: string | null,
  dataStatus: "PROVIDER_CONFIGURED" | "PROVIDER_NOT_AVAILABLE",
): string {
  if (provider === null) return "Provider produksi belum ditetapkan";
  if (dataStatus === "PROVIDER_NOT_AVAILABLE") {
    return "Provider sudah dipetakan, runtime belum aktif";
  }
  return CROSS_ASSET_DATA_STATUS_LABEL.PROVIDER_CONFIGURED;
}

export const CROSS_ASSET_DATA_STATUS_DETAIL = {
  PROVIDER_CONFIGURED:
    "Instrumen ini bagian dari universe pasar VSignal dan penyedia datanya " +
    "sudah dikonfigurasi. Ketersediaan data live belum diverifikasi, dan " +
    "sinyal beli/jual belum diterbitkan karena kalibrasi strategi dan risiko " +
    "lintas aset belum divalidasi.",
  PROVIDER_NOT_AVAILABLE:
    "Instrumen ini bagian dari universe pasar VSignal, namun provider " +
    "produksinya belum ditetapkan. Kapabilitas data gratis yang sudah " +
    "terverifikasi ditampilkan terpisah di bawah. Harga tidak ditampilkan " +
    "dan tidak diperkirakan.",
} as const;

export function crossAssetProviderStatusDetail(
  provider: string | null,
  dataStatus: "PROVIDER_CONFIGURED" | "PROVIDER_NOT_AVAILABLE",
  hasVerifiedCapability = false,
): string {
  if (hasVerifiedCapability) {
    return "Analisis tersedia menggunakan kapabilitas data yang telah diverifikasi. Status provider produksi ditampilkan terpisah dari kapabilitas analisis.";
  }
  if (provider !== null && dataStatus === "PROVIDER_NOT_AVAILABLE") {
    return "Pemetaan provider sudah ditetapkan, tetapi runtime production belum aktif. Kapabilitas data terverifikasi ditampilkan terpisah.";
  }
  return CROSS_ASSET_DATA_STATUS_DETAIL[dataStatus];
}

/**
 * Capability wording (D159, corrected D160). Derived from what a free
 * provider was *verified* to serve, never from configuration and never
 * from the canonical product timeframes.
 *
 * Two independent facts, never merged (D160):
 *
 * - **Production provider mapping** -- whether VSignal has frozen a vendor
 *   for this instrument. `PROVIDER_NOT_AVAILABLE` here is a statement
 *   about the *production* integration.
 * - **Verified zero-cost capability** -- what a controlled preflight
 *   actually observed.
 *
 * These can legitimately disagree: WTI has no frozen production provider
 * *and* a verified daily reference series. Saying only "Provider belum
 * tersedia" would contradict the evidence, so the two are worded apart.
 *
 * "Harga referensi" stays distinct from "Data harian (OHLC)": a published
 * daily benchmark is one value per date, not a bar. And an intraday label
 * names the probed timeframe, because one M15 response verifies M15 only.
 */
export const CROSS_ASSET_CAPABILITY_LABEL = {
  /** Only the probed timeframe is claimed -- "M15" means M15, not intraday. */
  INTRADAY_CANDLES: (timeframe: string | null) =>
    timeframe ? `Data ${timeframe} terverifikasi` : "Data intraday terverifikasi",
  D1_CANDLES: () => "Data harian (OHLC) terverifikasi",
  SPOT_QUOTE: () => "Harga referensi terverifikasi",
  DAILY_REFERENCE: () => "Harga referensi harian terverifikasi",
  NONE: () => "Belum ada kapabilitas terverifikasi",
} as const;

/** Rendered once, so the supervisor never reads availability as evidence. */
export const CROSS_ASSET_SCOPE_NOTE =
  "Universe pasar lintas aset (Forex, Logam, Energi, Indeks Saham) sudah " +
  "terdaftar secara resmi. Belum ada hasil historis, win rate, atau akurasi " +
  "untuk aset-aset ini.";
