/**
 * Supervisor-facing cross-asset copy (D156), Indonesian.
 *
 * Two rules this copy exists to enforce:
 *
 * 1. The assets are NOT "coming soon". They are part of the official
 *    VSignal market universe today; only the signal calibration and, for
 *    some instruments, the data integration are pending.
 * 2. No performance language. There is no cross-asset win rate, accuracy,
 *    Signal Coverage or historical evidence, so none is implied.
 */

/** Shown when Analyze is pressed on a cross-asset instrument. */
export const CROSS_ASSET_CALIBRATION_NOTICE =
  "Analisis sinyal lintas aset sedang dikalibrasi.\n" +
  "Data pasar tersedia terpisah dari validasi performa.";

export const CROSS_ASSET_DATA_STATUS_LABEL = {
  DATA_CONNECTED: "Data pasar terhubung",
  PROVIDER_NOT_AVAILABLE: "Penyedia data belum tersedia",
} as const;

export const CROSS_ASSET_DATA_STATUS_DETAIL = {
  DATA_CONNECTED:
    "Instrumen ini bagian dari universe pasar VSignal dan datanya terhubung. " +
    "Sinyal beli/jual belum diterbitkan karena kalibrasi strategi dan risiko " +
    "lintas aset belum divalidasi.",
  PROVIDER_NOT_AVAILABLE:
    "Instrumen ini bagian dari universe pasar VSignal, namun penyedia datanya " +
    "belum ditetapkan. Harga tidak ditampilkan dan tidak diperkirakan.",
} as const;

/** Rendered once, so the supervisor never reads availability as evidence. */
export const CROSS_ASSET_SCOPE_NOTE =
  "Universe pasar lintas aset (Forex, Logam, Energi, Indeks Saham) sudah " +
  "terdaftar secara resmi. Belum ada hasil historis, win rate, atau akurasi " +
  "untuk aset-aset ini.";
