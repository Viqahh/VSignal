"use client";

import { useEffect, useState } from "react";
import { Archive, Landmark, Telescope } from "lucide-react";
import { Badge } from "../../gold/ui";
import { TIMEFRAMES, type Dashboard, type ResearchFigures, type Shadow } from "../types";
import { accountName } from "./BrokerAccounts";
import { wib } from "./labels";
import { Disclosure, Figure, Note, Panel, Select, Tabs, signed } from "./parts";

type PerformanceData = Dashboard["performance"];
const SECTIONS = [{ id: "trading", label: "Trading Performance" }, { id: "research", label: "Strategy Research" }] as const;
const MODES = [{ value: "MT5_DEMO", label: "MT5 Demo" }, { value: "SIMULATED", label: "Internal simulation" }];
const FRAMES = [{ value: "ALL", label: "All timeframes" }, ...TIMEFRAMES.map((value) => ({ value, label: value }))];
const PERIODS = [{ value: "ALL", label: "All periods" }, { value: "30D", label: "30 days" }, { value: "90D", label: "90 days" }];

function Curve({ points, title, unit }: { points: number[]; title: string; unit: string }) {
  if (!points.length) return <p className="text-sm text-secondary-foreground">Curve unavailable until a trade closes.</p>;
  const values = [0, ...points];
  const low = Math.min(...values);
  const high = Math.max(...values);
  const span = high - low || 1;
  const path = values.map((value, i) => `${i ? "L" : "M"}${(i * 100 / (values.length - 1 || 1)).toFixed(2)},${(100 - (value - low) * 100 / span).toFixed(2)}`).join(" ");
  return <div>
    <svg className="h-36 w-full overflow-visible" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label={`${title}: ${points.length} trades, final value ${points.at(-1)} ${unit}`}>
      <path d={path} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" className="text-primary" />
    </svg>
    <div className="mt-2 flex justify-between text-xs text-secondary-foreground"><span>Start: 0 {unit}</span><span>End: {points.at(-1)} {unit}</span></div>
  </div>;
}

export function Performance({ dashboard }: { dashboard: Dashboard }) {
  const [section, setSection] = useState<(typeof SECTIONS)[number]["id"]>("trading");
  const [mode, setMode] = useState("MT5_DEMO");
  const [frame, setFrame] = useState("ALL");
  const [period, setPeriod] = useState("ALL");
  const [shadow, setShadow] = useState<{ accountId: string | undefined; data: Shadow } | null>(null);
  const [shadowLoading, setShadowLoading] = useState(false);
  const performance = dashboard.performance;
  const active = dashboard.broker_accounts?.find((item) => item.active);
  const visibleShadow = dashboard.account_id && shadow?.accountId === dashboard.account_id ? shadow.data : null;

  useEffect(() => {
    const accountId = dashboard.account_id;
    if (section !== "research" || !accountId) return;
    let cancelled = false;
    setShadow(null);
    void (async () => {
      setShadowLoading(true);
      try {
        const response = await fetch("/api/platform/shadow", { cache: "no-store", headers: { "X-VSignal-Account": accountId } });
        const data = response.ok ? await response.json() as Shadow : { state: "UNAVAILABLE", integrity: "UNAVAILABLE", backup: "UNAVAILABLE" } as Shadow;
        if (!cancelled) setShadow({ accountId, data });
      } catch {
        if (!cancelled) setShadow(null);
      } finally { if (!cancelled) setShadowLoading(false); }
    })();
    return () => { cancelled = true; };
  }, [section, dashboard.account_id]);

  const select = <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
    <div><p className="text-xs text-secondary-foreground">Active broker / account</p><p className="mt-2 text-sm">{active ? accountName(active) : "Unavailable"}</p></div>
    <Select label="Evidence type" value={mode} options={MODES} onChange={setMode} />
    <Select label="Timeframe" value={frame} options={FRAMES} onChange={setFrame} />
    <Select label="Period" value={period} options={PERIODS} onChange={setPeriod} />
  </div>;
  const data = performance.analytics?.[`${mode}:${frame}:${period}`];
  const cutoff = period === "ALL" ? 0 : data?.since_utc ? Date.parse(data.since_utc) : Infinity;
  const history = (performance.history ?? dashboard.execution.orders).filter((row) => row.account_mode === mode
    && (frame === "ALL" || row.timeframe === frame) && row.status === "CLOSED"
    && (cutoff === 0 || !!row.closed && Date.parse(row.closed) >= cutoff));

  return <div className="grid min-w-0 gap-4">
    <Tabs label="Performance" prefix="performance" items={[...SECTIONS]} value={section} onChange={setSection} />
    <div role="tabpanel" id="performance-panel-trading" aria-labelledby="performance-tab-trading" hidden={section !== "trading"} className={section === "trading" ? "grid min-w-0 gap-4" : "hidden"}>
      <Panel title="Trading results" icon={<Landmark size={18} />} aside={<Badge>{mode === "MT5_DEMO" ? "MT5 Demo" : "Simulation · no broker orders"}</Badge>}>
        {select}
        <p className="mt-3 text-xs text-secondary-foreground">Only closed trades from this account’s ledger, up to the latest 500 orders. Currency follows the broker account.</p>
        {data ? <>
          <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-border pt-5 sm:grid-cols-3 xl:grid-cols-6">
            <Figure label="Net P&L" value={data.net} tone={signed(data.net)} />
            <Figure label="Win rate" value={data.win_rate === null ? "Unavailable" : `${data.win_rate}%`} />
            <Figure label="Closed trades" value={data.closed_trades} />
            <Figure label="Profit factor" value={data.profit_factor ?? "Unavailable"} />
            <Figure label="Maximum outcome drawdown" value={data.max_drawdown ?? "Unavailable"} />
            <Figure label="Average actual RR" value="Unavailable" note="Cash risk per entry has not been reconciled." />
          </dl>
          {data.closed_trades < 30 && <p className="mt-4 text-xs text-amber-200">The sample remains small; these figures do not prove the strategy is profitable.</p>}
        </> : <p className="mt-4 text-sm text-secondary-foreground">Result summary unavailable.</p>}
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Realized result curve"><Curve title="Realized result curve" unit="account currency" points={(data?.curve ?? []).map((point) => Number(point.net)).filter(Number.isFinite)} /><p className="mt-2 text-xs text-secondary-foreground">Accumulated closed-trade results, not broker balance.</p></Panel>
        <Panel title="M15 / H1">
          <div className="grid gap-3 sm:grid-cols-2">
            {TIMEFRAMES.map((tf) => { const row = performance.analytics?.[`${mode}:${tf}:${period}`]; return <div key={tf} className="rounded-lg border border-border p-3">
              <h3 className="font-semibold text-primary">{tf}</h3>
              <p className="mt-1 text-sm">{row ? `${row.closed_trades} closed · Net ${row.net}` : "Unavailable"}</p>
              <p className="text-xs text-secondary-foreground">Win rate {row?.win_rate === null || !row ? "unavailable" : `${row.win_rate}%`}</p>
            </div>; })}
          </div>
        </Panel>
      </div>
      <Panel title="Trade history" aside={<Badge>{history.length} shown</Badge>}>
        {history.length === 0 ? <p className="text-sm text-secondary-foreground">No closed trades match these filters.</p> : <div className="overflow-x-auto"><table className="gm-table">
          <caption className="sr-only">Closed trade history {mode}</caption>
          <thead><tr>{["Exit", "TF", "Direction", "Lot", "Entry", "Exit price", "TP / SL", "Costs", "Outcome", "Net"].map((head) => <th key={head} scope="col">{head}</th>)}</tr></thead>
          <tbody>{history.map((row) => <tr key={row.intent_id}>
            <td data-label="Exit">{row.closed ? wib(row.closed) : "—"}</td><td data-label="TF">{row.timeframe}</td>
            <td data-label="Direction">{row.direction}</td><td data-label="Lot">{row.lot}</td>
            <td data-label="Entry">{row.entry ?? "—"}</td><td data-label="Exit price">{row.exit_price ?? "—"}</td>
            <td data-label="TP / SL">{row.tp ?? "—"} / {row.sl ?? "—"}</td>
            <td data-label="Costs">{row.fees ?? "—"}</td><td data-label="Outcome">{row.exit_reason ?? "—"}</td><td data-label="Net">{row.net ?? "—"}</td>
          </tr>)}</tbody>
        </table></div>}
      </Panel>
    </div>
    <div role="tabpanel" id="performance-panel-research" aria-labelledby="performance-tab-research" hidden={section !== "research"} className={section === "research" ? "grid min-w-0 gap-4" : "hidden"}>
      <Historical performance={performance} />
      <Forward shadow={visibleShadow} loading={shadowLoading || (shadow !== null && shadow.accountId !== dashboard.account_id)} />
    </div>
  </div>;
}

function Historical({ performance }: { performance: PerformanceData }) {
  const research = performance.research;
  const corrected = research?.corrected;
  const cells = (f: ResearchFigures & { expectancy_ci95?: [number, number] }) => <>
    <td data-label="Trades">{f.trades}</td><td data-label="Wins">{f.win_rate_pct}%</td>
    <td data-label="R / entry">{f.expectancy_r}</td><td data-label="PF">{f.profit_factor}</td>
    <td data-label="Max. DD">{f.max_drawdown_r} R</td>
    <td data-label="95% interval">{f.expectancy_ci95 ? `${f.expectancy_ci95[0]} to ${f.expectancy_ci95[1]} R` : "—"}</td></>;
  return <Panel title="Historical backtest · corrected data" icon={<Archive size={18} />} aside={<Badge kind="bad">Failed</Badge>}>
    {!corrected ? <p className="text-sm text-secondary-foreground">Corrected results unavailable.</p> : <>
      <Note>Historical simulation, not account results. No strategy met acceptance criteria.</Note>
      {TIMEFRAMES.map((frame) => <div key={frame} className="mt-5">
        <h3 className="mb-2 font-semibold text-primary">{frame}</h3>
        <div className="overflow-x-auto"><table className="gm-table">
          <caption className="sr-only">Corrected results {frame}</caption>
          <thead><tr>{["Strategy", "Trades", "Wins", "R / entry", "PF", "Max. DD", "95% interval"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody><tr><td data-label="Strategy">Baseline · 2022–25</td>{cells(corrected.timeframes[frame].baseline)}</tr>
            <tr><td data-label="Strategy">{corrected.timeframes[frame].candidate.name} · 2022–25</td>{cells(corrected.timeframes[frame].candidate)}</tr>
            <tr><td data-label="Strategy">Candidate · combined out-of-sample + 2026</td>{cells(corrected.timeframes[frame].candidate_oos)}</tr></tbody>
        </table></div>
      </div>)}
      <p className="mt-3 text-xs text-secondary-foreground">The 2022–25 rows compare the same period. Combined out-of-sample results include the 2026 test.</p>
      <p className="mt-4 text-sm text-amber-200">Correction: 83 days of hourly bars stored as M1 without spread were excluded. The 2026 test results and decision are unchanged.</p>
      <Disclosure title="Method and originally published figures" summary="Archive · open to compare">
        <p className="mb-3 text-xs text-secondary-foreground">Correction source: {corrected.source}. The original archive remains as published; the historical figures above use quarantined data.</p>
        {research && TIMEFRAMES.map((frame) => <div key={frame} className="mt-4">
          <h3 className="mb-2 font-semibold">{frame} · original archive</h3>
          <div className="overflow-x-auto"><table className="gm-table"><thead><tr>{["Strategy", "Trades", "Wins", "R / entry", "PF", "Max. DD", "95% interval"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
            <tbody><tr><td data-label="Strategy">Baseline 2022–25</td>{cells(research.timeframes[frame].baseline_2022_2025)}</tr>
              <tr><td data-label="Strategy">Candidate · combined out-of-sample</td>{cells(research.timeframes[frame].best_rejected.pooled_oos)}</tr></tbody></table></div>
        </div>)}
      </Disclosure>
    </>}
  </Panel>;
}

function Forward({ shadow, loading }: { shadow: Shadow | null; loading: boolean }) {
  const control = shadow?.control;
  const candidate = shadow?.candidate;
  const metric = (row: typeof control, name: string, suffix = "") => row?.metrics[name] === undefined ? "Unavailable" : `${row.metrics[name].toFixed(name === "pf" ? 2 : 3)}${suffix}`;
  return <Panel title="Shadow Research · H1" icon={<Telescope size={18} />} aside={<Badge kind="warn">Simulation · no orders</Badge>}>
    <p className="text-sm text-secondary-foreground">Canonical baseline compared with frozen MTF Breakout. Simulation only, with no broker orders or provisional PASS.</p>
    {loading ? <p role="status" className="mt-4 text-sm">Loading shadow data…</p> : !shadow || shadow.state === "UNAVAILABLE" ?
      <p className="mt-4 text-sm text-amber-200">Shadow data is unavailable for this account or device.</p> : shadow.state === "INTEGRITY_ERROR" ?
      <p role="alert" className="mt-4 text-sm text-red-300">Shadow integrity is invalid. Observation figures are withheld.</p> : <>
      {shadow.state === "STALE" && <p role="status" className="mt-4 text-sm text-amber-200">Collector data is stale; the latest figures below do not reflect current conditions.</p>}
      <p role="status" className="mt-4 text-sm text-amber-200">{shadow.validation_state === "INSUFFICIENT_DATA" ? "Insufficient evidence for validation." : shadow.validation_state === "AWAITING_VERDICT" ? "Observation threshold reached; awaiting formal verdict." : shadow.validation_state === "VERDICT_SEALED" ? "Formal verdict sealed." : "Validation status unavailable."}</p>
      <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Figure label="Observed days" value={`${Math.floor(shadow.observed_days ?? 0)} / ${shadow.minimum_days}`} />
        <Figure label="Closed candidate trades" value={`${candidate?.closed_trades ?? 0} / ${shadow.minimum_closed_trades}`} />
        <Figure label="Last update" value={shadow.last_update_utc ? `${wib(shadow.last_update_utc)} WIB` : "Unavailable"} />
        <Figure label="Data gaps" value={shadow.gaps ?? "Unavailable"} />
      </dl>
      <div className="mt-5 overflow-x-auto"><table className="gm-table"><caption className="sr-only">H1 shadow comparison</caption>
        <thead><tr>{["Evidence", "Records", "Closed trades", "Wins", "R / trade", "PF", "Max. DD", "Cumulative R"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{[["Baseline", control], ["MTF Breakout", candidate]].map(([label, row]) => { const item = row as typeof control; return <tr key={label as string}>
          <td data-label="Evidence">{label as string}</td><td data-label="Records">{item?.records ?? "—"}</td>
          <td data-label="Closed trades">{item?.closed_trades ?? "—"}</td>
          <td data-label="Wins">{item?.metrics.win_rate === undefined ? "Unavailable" : `${(item.metrics.win_rate * 100).toFixed(1)}%`}</td><td data-label="R / trade">{metric(item, "exp_r")}</td>
          <td data-label="PF">{metric(item, "pf")}</td><td data-label="Max. DD">{metric(item, "max_dd_r", " R")}</td><td data-label="Cumulative R">{metric(item, "net_r", " R")}</td>
        </tr>; })}</tbody>
      </table></div>
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <div><h3 className="mb-2 text-sm font-semibold">Cumulative R · baseline</h3><Curve title="Cumulative R baseline" unit="R" points={(control?.curve ?? []).map((p) => p.cumulative_r)} /></div>
        <div><h3 className="mb-2 text-sm font-semibold">Cumulative R · kandidat</h3><Curve title="Cumulative R kandidat" unit="R" points={(candidate?.curve ?? []).map((p) => p.cumulative_r)} /></div>
      </div>
      <Disclosure title="Observation health and rules" summary="View integrity, backups, and deadlines">
        <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
          <Figure label="Collector" value={shadow.state === "OK" ? "Healthy" : "Delayed"} /><Figure label="Ledger integrity" value={shadow.integrity === "VERIFIED" ? "Verified" : "Unavailable"} />
          <Figure label="Local backup" value={shadow.backup === "VERIFIED" ? "Verified" : "Unavailable"} />
          <Figure label="Data through" value={shadow.data_through_utc ? `${wib(shadow.data_through_utc)} WIB` : "—"} />
          <Figure label="Observation start" value={shadow.window_start_utc ? `${wib(shadow.window_start_utc)} WIB` : "—"} />
          <Figure label="Frozen deadline" value={shadow.deadline_utc ? `${wib(shadow.deadline_utc)} WIB` : "—"} />
        </dl>
        <p className="mt-3 text-xs text-secondary-foreground">At least 180 days and 100 closed candidate trades are required; only the sealed verdict is official. The local backup still needs an independent copy.</p>
        {candidate?.verdict != null && <p className="mt-2 text-sm">Official verdict available: {String((candidate.verdict as { decision?: string }).decision ?? "sealed")}</p>}
      </Disclosure>
    </>}
  </Panel>;
}
