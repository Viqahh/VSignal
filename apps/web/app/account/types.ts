// The shape the platform proxy returns. Mirrors
// services/engine/app/api/platform.py; nothing here is imported from it.

export const TIMEFRAMES = ["M15", "H1"] as const;
export type Timeframe = (typeof TIMEFRAMES)[number];

export type MonitoringState = "RUNNING" | "DEGRADED" | "BLOCKED" | "STOPPED" | "UNAVAILABLE";

export type Cycle = {
  bar_open_utc: string;
  recorded_utc: string;
  verification: string;
  reason: string;
  direction: string;
  alert: string;
};

export type Monitoring = {
  enabled: boolean;
  state: MonitoringState;
  detail: string;
  approval?: { approval_id: string | null; valid_until_utc: string | null; active: boolean };
  decision?: {
    verification: string | null;
    reason: string | null;
    direction: string | null;
    entry: string | null;
    bar_open_utc: string | null;
    quote_eligibility: string | null;
    checked_at_utc: string | null;
  };
  capture?: {
    closed_open_server: string;
    tick_time_server: string;
    chart_price_basis: "BID" | "LAST" | null;
    spread: string;
    host_observed_after_utc: string | null;
    verification: "UNVERIFIED";
  } | null;
  cycles?: Cycle[];
  counts?: { recorded: number; missed: number; verified: number };
};

export type Agent = {
  agent_id: string;
  label: string;
  device: string;
  created_utc: string;
  last_seen_utc: string | null;
  last_status: string | null;
  state: "LIVE" | "NOT_REPORTING" | "REVOKED";
};

export type Order = {
  intent_id: string;
  created: string;
  direction: string;
  lot: string;
  entry: string | null;
  sl: string | null;
  tp: string | null;
  status: string;
  ticket?: string | null;
  retcode?: string | null;
  exit_reason: string | null;
  net: string | null;
  timeframe: string;
  origin: string;
  refusals: string[];
};

export type ExecSettings = {
  mode: "DISABLED" | "SIMULATED" | "MT5_DEMO";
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
  close_after_24h: boolean;
  max_spread: string;
  max_exposure_lots: string;
  auto_execute: boolean;
  auto_timeframes: Timeframe[];
};

export type PerTimeframePerformance = {
  intents: number;
  blocked: number;
  closed_trades: number;
  wins: number;
  losses: number;
  targets: number;
  stops: number;
  net: string;
  win_rate: string | null;
  coverage: { cycles_recorded: number; verified: number; missed: number; window: string };
  limitations: string;
};

export type Alert = {
  id: number;
  created_utc: string;
  kind: string;
  severity: string;
  subject: string;
  detail: string;
  channel: string;
  delivery: string;
  attempts: number;
  last_error: string | null;
};

export type Dashboard = {
  email: string;
  synthetic_deployment: boolean;
  market_data: { state: string; detail: string | null; provenance: string | null };
  monitoring: Record<Timeframe, Monitoring>;
  agents: Agent[];
  execution: {
    settings: ExecSettings;
    connection: { kind?: string; connected_utc?: string };
    kill_switch: boolean;
    account: Record<string, string> | null;
    unrealized_pl: string | null;
    connected_account: Record<string, string> | null;
    connected_unrealized_pl: string | null;
    connected_positions: Record<string, string>[];
    positions: Record<string, string>[];
    unavailable_detail: string | null;
    orders: Order[];
    day: Record<string, string | number>;
    session_notice: string | null;
    live_send: { state: string; detail: string };
    status?: {
      state: "OFF" | "READY" | "RUNNING" | "PAUSED" | "BLOCKED"; reason: string; armed?: boolean;
      send?: { path: "SIMULATED" | "MT5_DEMO"; engine_verified: boolean; host_and_ea_verified: boolean; detail: string };
    };
    session?: {
      state: "OFF" | "READY" | "ARMED" | "PAUSED" | "BLOCKED" | "EXPIRED";
      detail: string; session_id: string | null; valid_until_utc: string | null;
      timeframes: string[]; max_lot: string | null; max_concurrent: number | null;
      policy: { review_id: string; valid_until_utc: string; account_masked: string; max_session_minutes: number } | null;
      readiness: { engine: string; host: string; ea: string };
      instructions: string | null;
    };
    authorization?: {
      review_id: string; valid_until_utc: string; current: boolean;
      max_lot: string; server: string; symbol: string;
    } | null;
  };
  performance: {
    by_timeframe: Record<Timeframe, PerTimeframePerformance>;
    by_account_mode: Record<string, Record<string, string | number | null>>;
    boundary: string;
  };
  alerts: {
    recent: Alert[];
    summary: Record<string, number>;
    opted_in: string[];
    delivery: { channel: string; state: string; detail: string };
    mobile?: { enabled: boolean; id_suffix: string | null; state: string };
  };
};

export const ALERT_KINDS = [
  "SIGNAL_ELIGIBLE",
  "MONITORING_DEGRADED",
  "MONITORING_STOPPED",
  "AGENT_NOT_REPORTING",
  "EXECUTION_FILLED",
  "EXECUTION_REJECTED",
  "POSITION_CLOSED_TARGET",
  "POSITION_CLOSED_STOP",
  "RISK_LIMIT_REACHED",
  "KILL_SWITCH_ENGAGED",
] as const;

export type LotPreviewAnswer = {
  capital: string;
  divisor: number;
  lot: string | null;
  blocked: boolean;
  detail: string;
  volume_min: string;
  volume_step: string;
  volume_max: string;
  hypothetical: boolean;
  note: string;
};
