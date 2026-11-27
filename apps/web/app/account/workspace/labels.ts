// Readable Indonesian labels for the engine's enums and fixed English texts. A value with no
// label is shown as the engine sent it (underscores removed), never replaced by a guess.

const LABELS: Record<string, string> = {
  // states
  OFF: "Nonaktif", READY: "Siap", RUNNING: "Berjalan", PAUSED: "Dijeda", BLOCKED: "Diblokir",
  ARMED: "Aktif (armed)", EXPIRED: "Kedaluwarsa", DEGRADED: "Terganggu", STOPPED: "Berhenti",
  UNAVAILABLE: "Tidak tersedia", NOT_READY: "Belum siap", UNKNOWN: "Belum diketahui",
  LIVE: "Melapor", NOT_REPORTING: "Tidak melapor", REVOKED: "Dicabut", AVAILABLE: "Tersedia",
  RECORD_ONLY: "Hanya dicatat",
  // execution
  DISABLED: "Nonaktif", SIMULATED: "Simulasi", MT5_DEMO: "MT5 Demo", SYNTHETIC: "Sintetis",
  MT5_LOCAL: "MT5 Demo (baca saja)",
  BOTH: "Buy & Sell", BUY_ONLY: "Buy saja", SELL_ONLY: "Sell saja",
  MANUAL: "Manual", AUTO_COMPOUND: "Auto Compound", RISK_PCT: "Berbasis risiko (%)",
  DYNAMIC: "Dinamis (ATR)", NONE: "Tanpa SL/TP", NOT_SENT: "Tidak terkirim", LOSS_GUARD: "Ditutup Victory AI di batas rugi", LIMITED: "Terbatas", RISK_LIMITED: "Dibatasi risiko",
  BROKER_HOURS: "Jam broker", CUSTOM: "Custom", CONSERVATIVE: "Conservative", BALANCED: "Balanced",
  // orders
  OPEN: "Terbuka", CLOSED: "Selesai", REJECTED: "Ditolak", UNCERTAIN: "Belum pasti",
  NOT_PLACED: "Tidak terkirim", REFUSED_BY_ADAPTER: "Ditolak adaptor", RESERVED: "Dicadangkan",
  AUTO: "Otomatis", DEMO_TRANSPORT_SMOKE: "Uji transport",
  // evidence
  VERIFIED: "Terverifikasi", BROKER_VERIFIED: "Terverifikasi broker", UNVERIFIED: "Belum terverifikasi",
  MISSED: "Terlewat", CLAIMED: "Diproses", EVIDENCE_NOT_FRESH: "Bukti tidak segar",
  CAPTURE_FAILED: "Pengambilan data gagal", EVIDENCE_REFUSED: "Bukti ditolak",
  QUOTE_STALE: "Harga kedaluwarsa", REFERENCE_MISMATCH: "Tidak cocok dengan pembanding",
  REFERENCE_AGREEMENT: "Cocok dengan pembanding", BROKER_EVIDENCE_VALID: "Bukti broker valid",
  // alerts
  SIGNAL_ELIGIBLE: "Sinyal memenuhi syarat", MONITORING_DEGRADED: "Pemantauan terganggu",
  MONITORING_STOPPED: "Pemantauan berhenti", AGENT_NOT_REPORTING: "Host tidak melapor",
  EXECUTION_FILLED: "Order terisi", EXECUTION_REJECTED: "Order ditolak",
  POSITION_CLOSED_TARGET: "Posisi ditutup di target", POSITION_CLOSED_STOP: "Posisi ditutup di stop",
  RISK_LIMIT_REACHED: "Batas risiko tercapai", KILL_SWITCH_ENGAGED: "Penghentian darurat aktif",
  BROKER_SIGNAL_OBSERVED: "Pengamatan BUY/SELL broker (pemantauan saja)", MONITORING_ONLY: "Pemantauan saja, bukan izin eksekusi",
  SIGNAL_EXPIRED: "Sinyal berakhir", NO_TRADE_SUMMARY: "Ringkasan NO_TRADE harian",
  MONITORING_STARTED: "Pemantauan dimulai", MONITORING_RECOVERED: "Pemantauan pulih",
  CANDLE_MISSED: "Candle terlewat", BROKER_DATA_STALE: "Data broker tidak segar",
  SESSION_EXPIRED: "Sesi native berakhir", EXECUTION_UNCERTAIN: "Hasil order belum pasti",
  POSITION_CLOSED_OTHER: "Posisi ditutup (lainnya)", DAILY_TRADES_REACHED: "Batas entri harian tercapai",
  MAX_POSITIONS_REACHED: "Batas posisi tercapai", TP_COOLDOWN: "Jeda setelah TP",
  MOBILE_TEST: "Uji notifikasi", AUTO_TRADING_STARTED: "Auto Trading Demo aktif",
  AUTO_TRADING_STOPPED: "Auto Trading Demo berhenti", TERMINAL_DISCONNECTED: "Terminal MT5 terputus",
  TERMINAL_RECOVERED: "Terminal MT5 tersambung lagi", BROKER_DEMO: "Akun Demo broker",
  BROKER_CONFIRMED: "Dikonfirmasi broker", PLANNED_NOT_SENT: "Direncanakan, tidak dikirim",
  ATTEMPTED: "Dicoba, belum dikonfirmasi broker", PLANNED: "Direncanakan", TEST: "Uji",
  // alert delivery
  RECORDED: "Dicatat", PENDING: "Menunggu", FAILED: "Gagal", DELIVERED: "Diteruskan ke kanal",
  HELD: "Ditahan, belum dikirim", DISPATCHED: "Diserahkan ke terminal, hasil belum diketahui",
  TERMINAL_ACCEPTED_UNVERIFIED: "Diterima terminal, belum terbukti sampai di ponsel",
  OWNER_CONFIRMED: "Penerimaan di ponsel dikonfirmasi pemilik",
  FAILED_NO_RETRY: "Gagal, tidak diulang", UNKNOWN_NO_RETRY: "Hasil tidak diketahui, tidak diulang",
  RATE_LIMITED: "Melebihi batas kirim, tidak dikirim", COOLDOWN: "Jeda pengulangan, tidak dikirim",
  INFO: "Info", WARNING: "Peringatan", WARN: "Peringatan", CRITICAL: "Kritis",
  // Demo session and broker account
  NO_SESSION: "Tidak ada sesi", NO_POLICY: "Tidak ada kebijakan", NOT_STARTED: "Belum dimulai",
  OUTSIDE_POLICY: "Di luar kebijakan", BINDING_MISMATCH: "Ikatan akun tidak cocok",
  NO_STRATEGY_PASSED: "Tidak ada strategi yang lulus",
};

export const label = (value: string | null | undefined): string =>
  value ? LABELS[value] ?? value.replaceAll("_", " ") : "—";

// The engine's fixed sentences. Anything it composes at run time stays as sent.
const TEXTS: Record<string, string> = {
  "Execution mode is DISABLED; nothing is placed.": "Mode eksekusi nonaktif; tidak ada order.",
  "Execution mode is DISABLED and the kill switch is engaged; nothing is placed.":
    "Mode eksekusi nonaktif dan penghentian darurat aktif; tidak ada order.",
  "The kill switch is engaged; no entry is placed.": "Penghentian darurat aktif; tidak ada entri.",
  "Demo sending lacks a current operator approval, a bound host or a verified terminal book.":
    "Pengiriman Demo belum memiliki persetujuan operator yang berlaku, host terikat, atau buku terminal terverifikasi.",
  "No connected broker account.": "Belum ada akun broker terhubung.",
  "No trading account is connected on this account.": "Belum ada akun trading terhubung.",
  "Paused by the owner; no new entries.": "Dijeda pemilik; tidak ada entri baru.",
  "Configured and connected; automatic entries not started.":
    "Terkonfigurasi dan terhubung; entri otomatis belum dimulai.",
  "Demo order sending remains disabled until operator approval, a bound host and a verified terminal book are present.":
    "Pengiriman order Demo tetap nonaktif sampai ada persetujuan operator, host terikat, dan buku terminal terverifikasi.",
  "Demo execution has current operator and device approval. Each entry still requires the risk gates and terminal validation.":
    "Eksekusi Demo memiliki persetujuan operator dan perangkat yang berlaku. Setiap entri tetap memerlukan gerbang risiko dan validasi terminal.",
  "No owner-approved Demo execution policy is provisioned. Start a Demo execution session from Victory AI app only after the policy is installed.":
    "Belum ada izin Demo untuk akun ini. Beri izin di Victory AI app, Auto Trading Demo.",
  "Broker-hours mode. No verified session calendar is available offline, so only the weekend close is enforced; holidays and session breaks are not known.":
    "Mode jam broker. Kalender sesi terverifikasi tidak tersedia, jadi hanya penutupan akhir pekan yang diterapkan; hari libur dan jeda sesi tidak diketahui.",
  "Alerts are recorded in this account's outbox. No push, email or webhook delivery is enabled on this deployment.":
    "Peringatan dicatat di kotak keluar akun ini. Tidak ada pengiriman push, email, atau webhook.",
  "Forward and simulated outcomes only, recorded by this account's own execution ledger. Historical backtest results are reported separately and are never mixed in here.":
    "Hasil akun hanya berasal dari ledger eksekusi akun ini. Backtest historis dilaporkan terpisah dan tidak pernah dicampur.",
  "Automatic monitoring is switched off.": "Pemantauan otomatis dimatikan.",
  "No candle has been cycled yet.": "Belum ada candle yang diproses.",
  "The last cycle verified.": "Siklus terakhir terverifikasi.",
  "No agent is reporting for this account, so nothing is observing.":
    "Tidak ada host yang melapor, jadi tidak ada pengamatan.",
  "Reduce the lot.": "Kurangi lot.",
  "the most recent recorded cycles only": "hanya siklus tercatat terbaru",
};
export const text = (value: string | null | undefined): string => value
  ? TEXTS[value] ?? value.replace(
    /^Automatic entries are armed for (.+); each still needs a fresh canonical BUY\/SELL and every risk gate\.$/,
    "Entri otomatis menyala untuk $1; setiap entri tetap memerlukan sinyal BUY/SELL baru dan semua gerbang risiko.")
  : "";

// A refusal by name: what is binding and what the owner can do about it.
const GATES: Record<string, string> = {
  "Kill switch": "Penghentian darurat masih aktif",
  "Execution mode": "Mode eksekusi belum cocok dengan akun terhubung",
  "Demo account": "Akun terhubung bukan akun Demo",
  "Symbol tradable": "Broker tidak mengizinkan perdagangan simbol ini",
  "Timed close support": "Broker tidak mendukung penutupan 24 jam",
  "Broker quote": "Harga broker tidak segar",
  Spread: "Spread melebihi batas",
  "Trading session": "Di luar jam perdagangan",
  "Concurrent positions": "Batas posisi bersamaan terpakai",
  "Account exposure known": "Eksposur akun tidak dapat dipastikan",
  "No opposing exposure": "Ada posisi berlawanan arah",
  "Trades today": "Batas entri hari ini tercapai",
  "M15 trades today": "Batas entri M15 hari ini tercapai",
  "H1 trades today": "Batas entri H1 hari ini tercapai",
  "Daily loss limit": "Batas rugi harian tercapai",
  "Daily profit target": "Target laba harian tercapai",
  "Cooldown after target": "Jeda setelah take profit",
  "Re-entry after stop": "Jatah entri ulang habis",
  "Exit policy": "Jarak SL/TP dinamis belum tersedia",
  "Volume rules": "Lot tidak memenuhi aturan volume",
  "Risk budget": "Risiko order melebihi sisa anggaran harian",
  "Risk-limited re-entry": "Entri ulang melebihi anggaran risiko",
  "Protective stop": "Stop pelindung tidak dapat dipasang",
  "Maximum exposure": "Batas eksposur lot tercapai",
  Margin: "Margin tidak cukup",
  "Direction filter": "Arah dibatasi",
  "Demo session": "Sesi Demo tidak berlaku; mulai atau lanjutkan dari Victory AI app",
  "Owner policy timeframe": "Timeframe di luar kebijakan pemilik",
  "Owner policy lot": "Lot melebihi kebijakan pemilik",
  "Owner policy MAX_CASH_LOSS_PER_ORDER": "Rugi per order melebihi kebijakan pemilik",
  "Owner policy MAX_CONCURRENT": "Batas posisi kebijakan pemilik terpakai",
  "Owner policy MAX_EXPOSURE_LOTS": "Batas eksposur kebijakan pemilik terlampaui",
  "Owner policy MAX_TRADES_PER_DAY": "Batas entri harian kebijakan pemilik tercapai",
  "Owner policy UNPRICED_OPEN_RISK": "Posisi terbuka tanpa stop; risikonya tidak diketahui",
  "Owner policy MAX_DAILY_LOSS": "Batas rugi harian kebijakan pemilik terlampaui",
};
export const gate = (name: string): string => GATES[name] ?? name;

export const BOUND_LABEL: Record<string, string> = {
  daily_risk_remaining: "risiko harian", trades_remaining: "jumlah entri",
  positions_remaining: "jumlah posisi", exposure_lots_remaining: "eksposur", max_spread: "spread",
};

const BADGE_FOR: Record<string, "good" | "bad" | "warn" | "flat"> = {
  RUNNING: "good", LIVE: "good", VERIFIED: "good", BROKER_VERIFIED: "good", OPEN: "good",
  DEGRADED: "warn", NOT_REPORTING: "warn", STALE: "warn", UNCERTAIN: "warn", MISSED: "warn",
  READY: "flat", PAUSED: "warn", OFF: "flat", ARMED: "warn", EXPIRED: "bad",
  BLOCKED: "bad", REVOKED: "bad", MISMATCH: "bad", UNAVAILABLE: "bad", REJECTED: "bad",
  STOPPED: "flat",
};
export const badge = (value: string | null | undefined) => BADGE_FOR[value ?? ""] ?? "flat";

export const wib = (value: string | null | undefined): string => {
  const at = value ? new Date(value) : null;
  return at && !Number.isNaN(at.getTime())
    ? at.toLocaleString("id-ID", { timeZone: "Asia/Jakarta", dateStyle: "short", timeStyle: "short" })
    : value || "—";
};
