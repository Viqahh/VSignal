// Readable English labels for the engine's enums and fixed texts. A value with no
// label is shown as the engine sent it (underscores removed), never replaced by a guess.

const LABELS: Record<string, string> = {
  OFF: "Off", READY: "Ready", RUNNING: "Running", PAUSED: "Paused", BLOCKED: "Blocked",
  ARMED: "Armed", EXPIRED: "Expired", DEGRADED: "Degraded", STOPPED: "Stopped",
  UNAVAILABLE: "Unavailable", NOT_READY: "Not ready", UNKNOWN: "Unknown",
  LIVE: "Reporting", NOT_REPORTING: "Not reporting", REVOKED: "Revoked", AVAILABLE: "Available",
  RECORD_ONLY: "Recorded only", MOBILE_BOUNDED: "Bounded mobile delivery",
  DISABLED: "Disabled", SIMULATED: "Simulated",
  MT5_DEMO: "MT5 Demo", SYNTHETIC: "Synthetic", MT5_LOCAL: "MT5 Demo (read only)",
  BOTH: "Buy and Sell", BUY_ONLY: "Buy only", SELL_ONLY: "Sell only",
  MANUAL: "Manual", AUTO_COMPOUND: "Auto Compound", RISK_PCT: "Risk based (%)",
  DYNAMIC: "Dynamic (ATR)", NONE: "No SL/TP", NOT_SENT: "Not sent",
  LOSS_GUARD: "Closed by Victory AI at the loss limit", LIMITED: "Limited",
  RISK_LIMITED: "Risk limited", BROKER_HOURS: "Broker hours",
  CUSTOM: "Custom", CONSERVATIVE: "Conservative", BALANCED: "Balanced",
  OPEN: "Open", CLOSED: "Closed", REJECTED: "Rejected", UNCERTAIN: "Uncertain",
  NOT_PLACED: "Not sent", REFUSED_BY_ADAPTER: "Refused by adapter", RESERVED: "Reserved",
  AUTO: "Automatic", DEMO_TRANSPORT_SMOKE: "Transport test",
  VERIFIED: "Verified", BROKER_VERIFIED: "Broker verified", UNVERIFIED: "Unverified",
  MISSED: "Missed", CLAIMED: "Processing", EVIDENCE_NOT_FRESH: "Evidence not fresh",
  CAPTURE_FAILED: "Capture failed", EVIDENCE_REFUSED: "Evidence refused",
  QUOTE_STALE: "Quote stale", REFERENCE_MISMATCH: "Reference mismatch",
  REFERENCE_AGREEMENT: "Reference agrees", BROKER_EVIDENCE_VALID: "Valid broker evidence",
  SIGNAL_ELIGIBLE: "Eligible signal", MONITORING_DEGRADED: "Monitoring degraded",
  MONITORING_STOPPED: "Monitoring stopped", AGENT_NOT_REPORTING: "Host not reporting",
  EXECUTION_FILLED: "Order filled", EXECUTION_REJECTED: "Order rejected",
  POSITION_CLOSED_TARGET: "Position closed at target", POSITION_CLOSED_STOP: "Position closed at stop",
  RISK_LIMIT_REACHED: "Risk limit reached", KILL_SWITCH_ENGAGED: "Emergency stop engaged",
  BROKER_SIGNAL_OBSERVED: "Broker BUY/SELL observation (monitoring only)",
  MONITORING_ONLY: "Monitoring only, not execution authorization",
  SIGNAL_EXPIRED: "Signal expired", NO_TRADE_SUMMARY: "Daily NO_TRADE summary",
  MONITORING_STARTED: "Monitoring started", MONITORING_RECOVERED: "Monitoring recovered",
  CANDLE_MISSED: "Candle missed", BROKER_DATA_STALE: "Broker data stale",
  SESSION_EXPIRED: "Native session expired", EXECUTION_UNCERTAIN: "Order outcome uncertain",
  POSITION_CLOSED_OTHER: "Position closed (other)", DAILY_TRADES_REACHED: "Daily entry limit reached",
  MAX_POSITIONS_REACHED: "Position limit reached", TP_COOLDOWN: "Post-TP cooldown",
  MOBILE_TEST: "Notification test", AUTO_TRADING_STARTED: "Auto Trading Demo started",
  AUTO_TRADING_STOPPED: "Auto Trading Demo stopped", TERMINAL_DISCONNECTED: "MT5 terminal disconnected",
  TERMINAL_RECOVERED: "MT5 terminal reconnected", BROKER_DEMO: "Broker Demo account",
  BROKER_CONFIRMED: "Broker confirmed", PLANNED_NOT_SENT: "Planned, not sent",
  ATTEMPTED: "Attempted, broker confirmation pending", PLANNED: "Planned", TEST: "Test",
  RECORDED: "Recorded", PENDING: "Pending", FAILED: "Failed", DELIVERED: "Passed to channel",
  HELD: "Held, not sent", DISPATCHED: "Handed to terminal, outcome unknown",
  TERMINAL_ACCEPTED_UNVERIFIED: "Accepted by terminal; handset delivery unverified",
  OWNER_CONFIRMED: "Handset receipt confirmed by owner", FAILED_NO_RETRY: "Failed; no retry",
  UNKNOWN_NO_RETRY: "Outcome unknown; no retry", RATE_LIMITED: "Send limit reached; not sent",
  COOLDOWN: "Repeat cooldown; not sent", INFO: "Info", WARNING: "Warning", WARN: "Warning",
  CRITICAL: "Critical", NO_SESSION: "No session", NO_POLICY: "No policy",
  NOT_STARTED: "Not started", OUTSIDE_POLICY: "Outside policy",
  BINDING_MISMATCH: "Account binding mismatch", NO_STRATEGY_PASSED: "No strategy passed",
};

export const label = (value: string | null | undefined): string =>
  value ? LABELS[value] ?? value.replaceAll("_", " ") : "—";

// The engine already supplies English explanations; preserve their exact meaning.
export const text = (value: string | null | undefined): string => value || "";

const GATES: Record<string, string> = {
  "Kill switch": "Emergency stop is still engaged",
  "Execution mode": "Execution mode does not match the connected account",
  "Demo account": "The connected account is not Demo",
  "Symbol tradable": "The broker does not allow trading this symbol",
  "Timed close support": "The broker does not support a 24-hour close",
  "Broker quote": "Broker quote is stale", Spread: "Spread exceeds the limit",
  "Trading session": "Outside trading hours", "Concurrent positions": "Concurrent position limit reached",
  "Account exposure known": "Account exposure is uncertain", "No opposing exposure": "Opposing position exists",
  "Trades today": "Today's entry limit reached", "M15 trades today": "Today's M15 entry limit reached",
  "H1 trades today": "Today's H1 entry limit reached", "Daily loss limit": "Daily loss limit reached",
  "Daily profit target": "Daily profit target reached", "Cooldown after target": "Post-TP cooldown active",
  "Re-entry after stop": "No re-entries remain", "Exit policy": "Dynamic SL/TP distance unavailable",
  "Volume rules": "Lot violates volume rules", "Risk budget": "Order risk exceeds remaining daily budget",
  "Risk-limited re-entry": "Re-entry exceeds the risk budget",
  "Protective stop": "Protective stop cannot be placed", "Maximum exposure": "Lot exposure limit reached",
  Margin: "Insufficient margin", "Direction filter": "Direction restricted",
  "Demo session": "Demo session invalid; start or resume it in the Victory AI app",
  "Owner policy timeframe": "Timeframe outside owner policy", "Owner policy lot": "Lot exceeds owner policy",
  "Owner policy MAX_CASH_LOSS_PER_ORDER": "Per-order loss exceeds owner policy",
  "Owner policy MAX_CONCURRENT": "Owner policy position limit reached",
  "Owner policy MAX_EXPOSURE_LOTS": "Owner policy exposure limit exceeded",
  "Owner policy MAX_TRADES_PER_DAY": "Owner policy daily entry limit reached",
  "Owner policy UNPRICED_OPEN_RISK": "Open position has no stop; its risk is unknown",
  "Owner policy MAX_DAILY_LOSS": "Owner policy daily loss limit exceeded",
};
export const gate = (name: string): string => GATES[name] ?? name;

export const BOUND_LABEL: Record<string, string> = {
  daily_risk_remaining: "daily risk", trades_remaining: "entries remaining",
  positions_remaining: "positions remaining", exposure_lots_remaining: "exposure",
  max_spread: "spread",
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
    ? at.toLocaleString("en-US", { timeZone: "Asia/Jakarta", dateStyle: "short", timeStyle: "short" })
    : value || "—";
};
