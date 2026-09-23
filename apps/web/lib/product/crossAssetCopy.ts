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
  "Analisis sinyal lintas aset sedang dikalibrasi.\n" +
  "Data pasar tersedia terpisah dari validasi performa.";

export const CROSS_ASSET_DATA_STATUS_LABEL = {
  PROVIDER_CONFIGURED: "Penyedia data sudah dikonfigurasi",
  PROVIDER_NOT_AVAILABLE: "Penyedia data belum tersedia",
} as const;

export const CROSS_ASSET_DATA_STATUS_DETAIL = {
  PROVIDER_CONFIGURED:
    "Instrumen ini bagian dari universe pasar VSignal dan penyedia datanya " +
    "sudah dikonfigurasi. Ketersediaan data live belum diverifikasi, dan " +
    "sinyal beli/jual belum diterbitkan karena kalibrasi strategi dan risiko " +
    "lintas aset belum divalidasi.",
  PROVIDER_NOT_AVAILABLE:
    "Instrumen ini bagian dari universe pasar VSignal, namun penyedia datanya " +
    "belum ditetapkan. Harga tidak ditampilkan dan tidak diperkirakan.",
} as const;

/**
 * Capability wording (D159). Derived from what a free provider was
 * *verified* to serve, never from configuration and never from the
 * canonical product timeframes.
 *
 * "Harga referensi" is deliberately distinct from "Data harian": a
 * published daily benchmark is one value per date, not an OHLC bar, and
 * calling it daily candle data would overstate it.
 */
export const CROSS_ASSET_CAPABILITY_LABEL = {
  INTRADAY_CANDLES: "Data intraday tersedia",
  D1_CANDLES: "Data harian tersedia",
  SPOT_QUOTE: "Harga referensi tersedia",
  DAILY_REFERENCE: "Harga referensi tersedia",
  NONE: "Provider belum tersedia",
} as const;

/** Rendered once, so the supervisor never reads availability as evidence. */
export const CROSS_ASSET_SCOPE_NOTE =
  "Universe pasar lintas aset (Forex, Logam, Energi, Indeks Saham) sudah " +
  "terdaftar secara resmi. Belum ada hasil historis, win rate, atau akurasi " +
  "untuk aset-aset ini.";
