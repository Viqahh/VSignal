/** Shapes the owner-local engine returns. Everything here is read-only to the page. */

/** Each is its own engine journal, session, approval and alert ledger. */
export const TIMEFRAMES = ["M15", "H1"] as const;
export type Timeframe = (typeof TIMEFRAMES)[number];

export type Cycle = {
  bar_open_utc: string;
  recorded_utc: string;
  verification: string;
  reason: string;
  direction: string;
  alert: string;
  session: string;
};

/**
 * What the owner-local scheduler process wrote about one timeframe. The engine
 * reads it to report and never to decide, and it reports `STOPPED` once the
 * scheduler's own heartbeat has expired, so a dead process is never shown as
 * monitoring. `NONE` means no scheduler is configured at all.
 */
export type SchedulerDetail = {
  state: "NONE" | "RUNNING" | "STOPPED" | "DEGRADED" | "BLOCKED";
  reason: string;
  last_bar_utc: string | null;
  last_cycle_utc: string | null;
  last_outcome: string | null;
  in_flight_bar_utc: string | null;
  missed_bars: number;
  cycles_attempted: number;
  cycles_recorded: number;
  heartbeat_utc: string | null;
  pid: number | null;
};

export type View = {
  simulated?: boolean;
  timeframe?: Timeframe;
  running: boolean;
  consent: boolean;
  device_bound: boolean;
  // BROKER_VERIFIED is the broker-first verdict: the capture is valid and the
  // decision came from the broker's own candles. It is deliberately not
  // VERIFIED, which means a second source corroborated the broker.
  verification: "VERIFIED" | "BROKER_VERIFIED" | "MISMATCH" | "STALE" | "UNAVAILABLE";
  broker_evidence_status?: "BROKER_EVIDENCE_VALID" | "UNVERIFIED" | "STALE";
  reference_status?: "REFERENCE_AGREEMENT" | "REFERENCE_MISMATCH" | "NOT_COMPARED"
    | "UNVERIFIED" | "STALE";
  // Broker-only path only: how much of the decided series this engine
  // witnessed itself, and how much the owner attested from a chart export.
  candle_history?: { CAPTURE: number; BOOTSTRAP: number };
  trade_eligible?: boolean;
  reason: string;
  broker: null | { server: string; symbol: string; bid: string; ask: string;
    chart_price_basis?: "BID" | "LAST" | null;
    bridge_read_at_utc?: string; file_modified_utc?: string; terminal_capture_utc?: string | null;
    host_observed_before_utc?: string | null; host_observed_after_utc?: string | null;
    closed_open_server: string; closed_open_utc?: string;
    running_open_server?: string; session_gap?: boolean;
    capture_after_utc?: string | null };
  reference: null | { provider: string; symbol: string; open_utc: string; close: string;
    price_basis?: "BID" | "ASK" | "MID" | "LAST" | "UNSPECIFIED" };
  decision: null | { direction: string; generated_at: string; latest_observation: string;
    entry: string | null };
  differences?: Record<string, string>;
  signed_differences?: Record<string, string>;
  alert: string;
  quote_eligibility?: "ELIGIBLE" | "UNAPPROVED" | "UNVERIFIED" | "MISMATCH" | "STALE";
  delivery: string;
  handoff_withdrawal_failed?: string | null;
  checked_at_utc?: string;
  cycles?: Cycle[];
  monitor?: {
    last_processed_bar_utc: string | null;
    latest: Cycle | null;
    cycles_recorded: number;
    missed?: number;
    gaps: number;
    interrupted: number;
    last_cycle_utc: string | null;
    manual_session: string;
    /** The local scheduler's own state, or NONE where none is configured (G8A). */
    scheduler: string;
    scheduler_detail?: SchedulerDetail;
    provenance: string;
    notification: string;
  };
};

export type Gate = { name: string; state: "PASS" | "BLOCK" | "INFO"; detail: string };

export type Candle = { open_utc: string; open: string; high: string; low: string; close: string };

export type Order = {
  intent_id: string;
  created: string;
  trade_day: string;
  account_mode: string;
  direction: string;
  lot: string;
  entry: string | null;
  planned_entry?: string | null;
  sl: string | null;
  tp: string | null;
  status: string;
  retcode: string | null;
  ticket: string | null;
  refusals: string[];
  signal_bar: string | null;
  signal_nonce: string | null;
  closed: string | null;
  exit_price: string | null;
  exit_reason: string | null;
  gross: string | null;
  fees: string | null;
  net: string | null;
  /** Absent on ledgers written before G6, which were all M15 and manual. */
  timeframe?: "M15" | "H1" | "SMOKE";
  origin?: "MANUAL" | "AUTO" | "DEMO_ONLY_UAT" | "DEMO_TRANSPORT_SMOKE";
};

export type AutoTimeframe = "M15" | "H1";

export type AutoAttempt = {
  timeframe: AutoTimeframe;
  bar_open: string;
  nonce: string;
  direction: string;
  claimed: string;
  outcome: string;
  intent_id: string | null;
  detail: string | null;
};

export type AutoView = {
  enabled: boolean;
  timeframes: AutoTimeframe[];
  h1_filter_for_m15: "INACTIVE";
  candidates: Record<AutoTimeframe, { state: string; detail: string }>;
  attempts: AutoAttempt[];
  detail: string;
};

export type AutoResult = {
  state: string;
  detail?: string;
  events: string[];
  timeframes: Partial<Record<AutoTimeframe, { state: string; detail?: string; outcome?: string }>>;
};

export type ExecSettings = {
  mode: "DISABLED" | "SIMULATED";
  direction: "BOTH" | "BUY_ONLY" | "SELL_ONLY";
  lot_mode: "AUTO_COMPOUND" | "MANUAL";
  manual_lot: string;
  equity_divisor: number;
  exit_mode: "MANUAL" | "DYNAMIC";
  tp_distance: string;
  sl_distance: string;
  session_mode: "BROKER_HOURS" | "CUSTOM";
  session_start: string;
  session_end: string;
  daily_profit_target_pct: string;
  daily_loss_limit_pct: string;
  max_trades_per_day: number;
  max_concurrent: number;
  cooldown_minutes_after_tp: number;
  max_reentry_after_sl: number;
  max_spread?: string;
  max_exposure_lots?: string;
  auto_execute?: boolean;
  auto_timeframes?: AutoTimeframe[];
};

export type ExecView = {
  auto?: AutoView;
  simulated: boolean;
  execution_authorization: { simulated: string; mt5_demo: string; live: string };
  connection: { kind: string | null; state: "CONNECTED" | "DISCONNECTED"; error: string | null;
    connected_at_utc?: string };
  account: null | { login_masked: string; server: string; currency: string; is_demo: boolean;
    balance: string; equity: string; free_margin: string; leverage: number; provenance: string;
    read_at_utc: string };
  symbol_spec: null | { symbol: string; volume_min: string; volume_step: string;
    volume_max: string; contract_size: string; digits: number; commission_per_lot: string;
    trade_allowed: boolean };
  quote: null | { bid: string; ask: string; at_utc: string };
  candles: Candle[];
  positions: { ticket: string; intent_id: string; direction: string; lot: string; entry: string;
    sl: string; tp: string; opened_utc: string }[];
  settings: ExecSettings;
  kill_switch: boolean;
  plan: null | { allowed: boolean; gates: Gate[]; lot: string | null; sl: string | null;
    tp: string | null; reference_price: string | null };
  signal: { direction: string; bar_open_utc: string | null; entry: string | null;
    verification: string; timeframe?: AutoTimeframe };
  orders: Order[];
  performance: Record<string, { closed_trades: number; wins: number; losses: number; net: string;
    win_rate: string | null; sample_note: string }>;
  day: { trade_day: string; entries: number; closed: number; blocked: number; targets: number;
    stops: number; realized: string; last_target_close: string | null };
  clock: { now_utc: string; replay_bars: number; replay_label: string;
    trade_day_jakarta: string; in_session: boolean };
  exit_policy: { mode: "MANUAL" | "DYNAMIC"; status: "AVAILABLE" | "UNAVAILABLE"; detail: string };
  session_policy: { mode: "BROKER_HOURS" | "CUSTOM"; calendar: string; detail: string };
  notice: string;
};

export type ExecAction =
  | "exec"
  | "exec-connect"
  | "exec-disconnect"
  | "exec-settings"
  | "exec-submit"
  | "exec-step"
  | "exec-kill"
  | "exec-reset"
  | "exec-auto";

export const TABS = [
  { id: "overview", label: "Overview" },
  { id: "monitoring", label: "Monitoring" },
  { id: "execution", label: "Auto Execution" },
  { id: "history", label: "Trade History" },
  { id: "settings", label: "Settings" },
] as const;

export type TabId = (typeof TABS)[number]["id"];
