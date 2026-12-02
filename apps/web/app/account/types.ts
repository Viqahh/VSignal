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
  approval?: { approval_id: string | null; valid_from_utc?: string | null; valid_until_utc: string | null; active: boolean };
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
  account_mode?: string;
  created: string;
  closed?: string | null;
  exit_price?: string | null;
  gross?: string | null;
  fees?: string | null;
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
  lot_mode: "AUTO_COMPOUND" | "MANUAL" | "RISK_PCT";
  manual_lot: string;
  equity_divisor: number;
  exit_mode: "MANUAL" | "DYNAMIC" | "NONE";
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
  strategy_profile: "CUSTOM" | "CONSERVATIVE" | "BALANCED";
  rr_ratio?: "1" | "2" | null;
  risk_per_trade_pct: string;
  reentry_mode: "LIMITED" | "RISK_LIMITED" | "OFF";
  daily_limit_unit: "PCT" | "USD";
  daily_profit_target_usd: string;
  daily_loss_limit_usd: string;
  m15: TimeframeSettings | null;
  h1: TimeframeSettings | null;
  starting_capital?: string | null;
};

export type TimeframeSettings = {
  direction: ExecSettings["direction"] | null;
  exit_mode: ExecSettings["exit_mode"] | null;
  sl_distance: string | null;
  tp_distance: string | null;
  manual_lot: string | null;
  max_trades_per_day: number | null;
  max_spread: string | null;
};

export type FrameLimits = {
  enabled: boolean;
  effective: Pick<ExecSettings, "direction" | "lot_mode" | "manual_lot" | "risk_per_trade_pct"
    | "exit_mode" | "sl_distance" | "tp_distance" | "reentry_mode" | "max_reentry_after_sl"
    | "max_trades_per_day" | "max_concurrent" | "max_spread" | "max_exposure_lots"
    | "daily_limit_unit">;
  timeframe_trades_cap: number | null;
  owner_policy_binds?: string[];
  max_spread?: string;
  daily_loss_limit: string;
  daily_profit_target: string;
  daily_risk_used: string;
  daily_risk_remaining: string | null;
  trades_remaining: number;
  positions_remaining: number;
  exposure_lots_remaining: string;
  sides: Record<"BUY" | "SELL", {
    blocked: boolean; lot: string | null; sl: string | null; tp: string | null;
  }>;
  blocks: { gate: string; detail: string }[];
};

export type Limits = {
  available: boolean;
  detail?: string;
  profile?: string;
  day_open_equity?: string;
  realized_today?: string;
  timeframes: Partial<Record<Timeframe, FrameLimits>>;
};

export type ResearchFigures = {
  trades: number; win_rate_pct: number; expectancy_r: number; profit_factor: number;
  max_drawdown_r: number;
};

export type Research = {
  verdict: string;
  holdout: string;
  data_quality?: {
    interval: string; verdict_changed: boolean;
    corrected_baseline_expectancy_r: Record<Timeframe, number>;
  };
  timeframes: Record<Timeframe, {
    baseline_2022_2025: ResearchFigures;
    baseline_holdout_2026: ResearchFigures;
    preset_distances_2022_2025: ResearchFigures;
    best_rejected: {
      name: string; status: string; holdout_2026: ResearchFigures; pooled_oos: ResearchFigures;
      failed_gates: string[];
    };
  }>;
  corrected?: {
    source: string; method: string; verdict: string;
    timeframes: Record<Timeframe, {
      baseline: ResearchFigures & { expectancy_ci95: [number, number] };
      candidate: ResearchFigures & { name: string; sample: string; expectancy_ci95: [number, number] };
      candidate_oos: ResearchFigures & { name: string; sample: string; expectancy_ci95: [number, number] };
    }>;
  };
};

export type Shadow = {
  state: "OK" | "STALE" | "INTEGRITY_ERROR" | "UNAVAILABLE";
  validation_state?: "INSUFFICIENT_DATA" | "AWAITING_VERDICT" | "VERDICT_SEALED";
  integrity: string; backup: string; last_update_utc?: string; last_ok_utc?: string;
  data_through_utc?: string; gaps?: number; window_start_utc?: string;
  observed_days?: number; minimum_days?: number; minimum_closed_trades?: number;
  deadline_utc?: string;
  control?: { id: string; records: number; closed_trades: number; metrics: Record<string, number>;
    curve: { at_utc: string; cumulative_r: number }[]; verdict: unknown | null };
  candidate?: Shadow["control"];
};

export type PerTimeframePerformance = {
  intents: number | null;
  blocked: number | null;
  closed_trades: number | null;
  wins: number | null;
  losses: number | null;
  targets: number | null;
  stops: number | null;
  net: string | null;
  win_rate: string | null;
  account_mode?: string | null;
  by_account_mode?: Record<string, {
    closed_trades: number; wins: number; losses: number; targets: number; stops: number;
    net: string; win_rate: string | null; blocked: number; limitations: string;
  }>;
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
  context?: { timeframe?: string; evidence?: string; occurred_utc?: string; expires_utc?: string };
  read_utc?: string | null;
  mobile_state?: string | null;
};

export type BrokerAccount = {
  id: string; label: string; active: boolean; connection: "LIVE" | "STALE" | "NEVER";
  terminal: {
    server: string; login_masked: string; currency: string; cent: boolean; balance: string; equity: string;
    free_margin: string | null; leverage: number | null; margin_mode: number | null; symbol: string | null;
    bid: string | null; ask: string | null; positions: number | null; pending: number | null;
    utc_offset_seconds: number | null; read_at_utc: string | null; tick_at_utc: string | null;
  } | null;
  specification: Record<string, string | number>; unavailable: string[]; cash_note: string | null;
};

export type Dashboard = {
  email: string;
  account_id?: string;
  broker_accounts?: BrokerAccount[];
  switch_blockers?: string[];
  journey?: { code: string; state: "OK" | "TODO" | "WARN" | "UNKNOWN"; reason?: string; until?: string | null;
    profile?: string | null; fault?: string | null; server?: string | null; order_code?: boolean }[];
  observation_only?: boolean;
  operation?: {
    state: string; market: "OPEN" | "CLOSED" | "UNKNOWN";
    session: { kind?: string | null; deadline_utc?: string | null; max_until_utc?: string | null;
      ended_utc?: string | null; ended_reason?: string | null };
    recovery: { state: string; reason?: string; used?: number; limit?: number };
    timeframes: Record<Timeframe, { enabled: boolean; last_observation_utc: string | null;
      next_utc: string | null; missed_candle_utc: string | null }>;
  };
  synthetic_deployment: boolean;
  market_data: { state: string; detail: string | null; provenance: string | null };
  windows_session?: { active: boolean; cutoff: boolean; demo_capability: boolean; scope?: "MONITORING" | "DEMO";
    phase?: string; session_id?: string; deadline_utc?: string } | null;
  monitoring: Record<Timeframe, Monitoring>;
  agents: Agent[];
  execution: {
    settings: ExecSettings;
    limits?: Limits;
    owner_policy?: {
      review_id?: string;
      max_cash_loss_per_order: string; max_daily_loss: string; max_trades_per_day: number;
      max_exposure_lots: string; max_lot: string; max_concurrent: number; current: boolean;
      allow_unprotected?: boolean; valid_until_utc?: string;
    } | null;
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
    day: {
      [key: string]: unknown; entries?: number; realized?: string;
      by_account_mode?: Record<string, {
        entries: number; closed: number; targets: number; stops: number; blocked: number;
        realized: string;
      }>;
    };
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
    analytics?: Record<string, { since_utc: string | null; closed_trades: number; net: string; win_rate: string | null;
      profit_factor: string | null; max_drawdown: string | null;
      curve: { at_utc: string; net: string }[] }>;
    history?: Order[];
    by_timeframe: Record<Timeframe, PerTimeframePerformance>;
    by_account_mode: Record<string, Record<string, string | number | null>>;
    boundary: string;
    by_profile?: {
      profile: string; timeframe: string; account_mode: string; closed_trades: number;
      wins: number; net: string;
    }[];
    research?: Research;
  };
  alerts: {
    recent: Alert[];
    summary: Record<string, number>;
    opted_in: string[];
    delivery: { channel: string; state: string; detail: string };
    mobile?: { enabled: boolean; id_suffix: string | null; state: string };
    timeframes?: Record<Timeframe, boolean>;
    readiness?: {
      state: "READY" | "DISABLED" | "NOT_READY"; can_test: boolean;
      handset_verified_at: string | null; host: string | null;
      gates: { code: string; state: "PASS" | "BLOCK" | "UNKNOWN" }[];
    };
    authorization?: { scope: string; current: boolean; valid_until_utc: string; max_messages: number; kinds: string[] } | null;
    windows?: {
      policy: { review_id: string; valid_until_utc: string; used: boolean } | null;
      session: { scope: string; deadline_utc: string; max_messages: number; kinds: string[] } | null;
    } | null;
    last_test?: { alert_id: number; state: string; created_utc: string; current_pairing?: boolean } | null;
    proposed?: string[];
  };
};

export const ALERT_KINDS = [
  "SIGNAL_ELIGIBLE", "BROKER_SIGNAL_OBSERVED", "SIGNAL_EXPIRED", "NO_TRADE_SUMMARY",
  "MONITORING_STARTED", "MONITORING_STOPPED", "MONITORING_DEGRADED", "MONITORING_RECOVERED",
  "CANDLE_MISSED", "BROKER_DATA_STALE", "AGENT_NOT_REPORTING", "SESSION_EXPIRED",
  "EXECUTION_FILLED", "EXECUTION_REJECTED", "EXECUTION_UNCERTAIN",
  "AUTO_TRADING_STARTED", "AUTO_TRADING_STOPPED", "TERMINAL_DISCONNECTED", "TERMINAL_RECOVERED",
  "POSITION_CLOSED_TARGET", "POSITION_CLOSED_STOP", "POSITION_CLOSED_OTHER",
  "RISK_LIMIT_REACHED", "DAILY_TRADES_REACHED", "MAX_POSITIONS_REACHED", "TP_COOLDOWN",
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
