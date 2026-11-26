"use client";

import { useEffect, useState } from "react";
import { Archive, Landmark, Telescope } from "lucide-react";
import { Badge } from "../../gold/ui";
import { TIMEFRAMES, type Dashboard, type ResearchFigures, type Shadow } from "../types";
import { accountName } from "./BrokerAccounts";
import { wib } from "./labels";
import { Disclosure, Figure, Note, Panel, Select, Tabs, signed } from "./parts";

type PerformanceData = Dashboard["performance"];
type Act = (action: string, body?: unknown, message?: string) => void;
const SECTIONS = [{ id: "trading", label: "Trading Performance" }, { id: "research", label: "Strategy Research" }] as const;
const MODES = [{ value: "MT5_DEMO", label: "MT5 Demo" }, { value: "SIMULATED", label: "Simulasi internal" }];
const FRAMES = [{ value: "ALL", label: "Semua timeframe" }, ...TIMEFRAMES.map((value) => ({ value, label: value }))];
const PERIODS = [{ value: "ALL", label: "Semua periode" }, { value: "30D", label: "30 hari" }, { value: "90D", label: "90 hari" }];

function Curve({ points, title, unit }: { points: number[]; title: string; unit: string }) {
  if (!points.length) return <p className="text-sm text-secondary-foreground">Kurva belum tersedia tanpa transaksi selesai.</p>;
  const values = [0, ...points];
  const low = Math.min(...values);
  const high = Math.max(...values);
  const span = high - low || 1;
  const path = values.map((value, i) => `${i ? "L" : "M"}${(i * 100 / (values.length - 1 || 1)).toFixed(2)},${(100 - (value - low) * 100 / span).toFixed(2)}`).join(" ");
  return <div>
    <svg className="h-36 w-full overflow-visible" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label={`${title}: ${points.length} transaksi, nilai akhir ${points.at(-1)} ${unit}`}>
      <path d={path} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" className="text-primary" />
    </svg>
    <div className="mt-2 flex justify-between text-xs text-secondary-foreground"><span>Awal: 0 {unit}</span><span>Akhir: {points.at(-1)} {unit}</span></div>
  </div>;
}

export function Performance({ dashboard, busy, act }: { dashboard: Dashboard; busy: boolean; act: Act }) {
  const [section, setSection] = useState<(typeof SECTIONS)[number]["id"]>("trading");
  const [mode, setMode] = useState("MT5_DEMO");
  const [frame, setFrame] = useState("ALL");
  const [period, setPeriod] = useState("ALL");
  const [shadow, setShadow] = useState<Shadow | null>(null);
  const [shadowLoading, setShadowLoading] = useState(false);
  const performance = dashboard.performance;
  const active = dashboard.broker_accounts?.find((item) => item.active);
  const blockers = dashboard.switch_blockers ?? [];

  useEffect(() => {
    if (section !== "research") return;
    let cancelled = false;
    void (async () => {
      setShadowLoading(true);
      try {
        const response = await fetch("/api/platform/shadow", { cache: "no-store" });
        const data = response.ok ? await response.json() as Shadow : { state: "UNAVAILABLE", integrity: "UNAVAILABLE", backup: "UNAVAILABLE" } as Shadow;
        if (!cancelled) setShadow(data);
      } catch {
        if (!cancelled) setShadow({ state: "UNAVAILABLE", integrity: "UNAVAILABLE", backup: "UNAVAILABLE" });
      } finally { if (!cancelled) setShadowLoading(false); }
    })();
    return () => { cancelled = true; };
  }, [section, dashboard.account_id]);

  const select = <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
    {active && <Select label="Broker / akun" value={active.id}
      options={dashboard.broker_accounts!.map((item) => ({ value: item.id, label: accountName(item), disabled: item.id !== active.id && (busy || blockers.length > 0) }))}
      onChange={(id) => { if (id !== active.id) act("accounts-activate", { account_id: id }, "Akun broker diganti; hasil tiap akun tetap terpisah."); }}
      warn={blockers.length > 0 ? "Ganti akun tersedia setelah aktivitas akun selesai." : undefined} />}
    <Select label="Jenis bukti" value={mode} options={MODES} onChange={setMode} />
    <Select label="Timeframe" value={frame} options={FRAMES} onChange={setFrame} />
    <Select label="Periode" value={period} options={PERIODS} onChange={setPeriod} />
  </div>;
  const data = performance.analytics?.[`${mode}:${frame}:${period}`];
  const cutoff = period === "ALL" ? 0 : data?.since_utc ? Date.parse(data.since_utc) : Infinity;
  const history = (performance.history ?? dashboard.execution.orders).filter((row) => row.account_mode === mode
    && (frame === "ALL" || row.timeframe === frame) && row.status === "CLOSED"
    && (cutoff === 0 || !!row.closed && Date.parse(row.closed) >= cutoff));

  return <div className="grid min-w-0 gap-4">
    <Tabs label="Kinerja" prefix="performance" items={[...SECTIONS]} value={section} onChange={setSection} />
    <div role="tabpanel" id="performance-panel-trading" aria-labelledby="performance-tab-trading" hidden={section !== "trading"} className={section === "trading" ? "grid min-w-0 gap-4" : "hidden"}>
      <Panel title="Hasil trading" icon={<Landmark size={18} />} aside={<Badge>{mode === "MT5_DEMO" ? "MT5 Demo" : "Simulasi · tanpa order broker"}</Badge>}>
        {select}
        <p className="mt-3 text-xs text-secondary-foreground">Hanya transaksi selesai dari ledger akun ini, maksimal 500 order terbaru. Mata uang mengikuti akun broker.</p>
        {data ? <>
          <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-border pt-5 sm:grid-cols-3 xl:grid-cols-6">
            <Figure label="Net P&L" value={data.net} tone={signed(data.net)} />
            <Figure label="Rasio menang" value={data.win_rate === null ? "Belum tersedia" : `${data.win_rate}%`} />
            <Figure label="Transaksi selesai" value={data.closed_trades} />
            <Figure label="Profit factor" value={data.profit_factor ?? "Belum tersedia"} />
            <Figure label="Drawdown maks. hasil" value={data.max_drawdown ?? "Belum tersedia"} />
            <Figure label="RR aktual rata-rata" value="Belum tersedia" note="Risiko uang per entri belum direkonsiliasi." />
          </dl>
          {data.closed_trades < 30 && <p className="mt-4 text-xs text-amber-200">Sampel masih kecil; angka ini belum membuktikan strategi menguntungkan.</p>}
        </> : <p className="mt-4 text-sm text-secondary-foreground">Ringkasan hasil tidak tersedia.</p>}
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Kurva hasil terealisasi"><Curve title="Kurva hasil terealisasi" unit="mata uang akun" points={(data?.curve ?? []).map((point) => Number(point.net)).filter(Number.isFinite)} /><p className="mt-2 text-xs text-secondary-foreground">Akumulasi hasil trade selesai, bukan saldo broker.</p></Panel>
        <Panel title="M15 / H1">
          <div className="grid gap-3 sm:grid-cols-2">
            {TIMEFRAMES.map((tf) => { const row = performance.analytics?.[`${mode}:${tf}:${period}`]; return <div key={tf} className="rounded-lg border border-border p-3">
              <h3 className="font-semibold text-primary">{tf}</h3>
              <p className="mt-1 text-sm">{row ? `${row.closed_trades} selesai · Net ${row.net}` : "Belum tersedia"}</p>
              <p className="text-xs text-secondary-foreground">Rasio menang {row?.win_rate === null || !row ? "belum tersedia" : `${row.win_rate}%`}</p>
            </div>; })}
          </div>
        </Panel>
      </div>
      <Panel title="Riwayat transaksi" aside={<Badge>{history.length} ditampilkan</Badge>}>
        {history.length === 0 ? <p className="text-sm text-secondary-foreground">Tidak ada transaksi selesai untuk filter ini.</p> : <div className="overflow-x-auto"><table className="gm-table">
          <caption className="sr-only">Riwayat transaksi selesai {mode}</caption>
          <thead><tr>{["Keluar", "TF", "Arah", "Lot", "Masuk", "Keluar harga", "TP / SL", "Biaya", "Hasil", "Net"].map((head) => <th key={head} scope="col">{head}</th>)}</tr></thead>
          <tbody>{history.map((row) => <tr key={row.intent_id}>
            <td data-label="Keluar">{row.closed ? wib(row.closed) : "—"}</td><td data-label="TF">{row.timeframe}</td>
            <td data-label="Arah">{row.direction}</td><td data-label="Lot">{row.lot}</td>
            <td data-label="Masuk">{row.entry ?? "—"}</td><td data-label="Keluar harga">{row.exit_price ?? "—"}</td>
            <td data-label="TP / SL">{row.tp ?? "—"} / {row.sl ?? "—"}</td>
            <td data-label="Biaya">{row.fees ?? "—"}</td><td data-label="Hasil">{row.exit_reason ?? "—"}</td><td data-label="Net">{row.net ?? "—"}</td>
          </tr>)}</tbody>
        </table></div>}
      </Panel>
    </div>
    <div role="tabpanel" id="performance-panel-research" aria-labelledby="performance-tab-research" hidden={section !== "research"} className={section === "research" ? "grid min-w-0 gap-4" : "hidden"}>
      <Historical performance={performance} />
      <Forward shadow={shadow} loading={shadowLoading} />
    </div>
  </div>;
}

function Historical({ performance }: { performance: PerformanceData }) {
  const research = performance.research;
  const corrected = research?.corrected;
  const cells = (f: ResearchFigures & { expectancy_ci95?: [number, number] }) => <>
    <td data-label="Transaksi">{f.trades}</td><td data-label="Menang">{f.win_rate_pct}%</td>
    <td data-label="R / entri">{f.expectancy_r}</td><td data-label="PF">{f.profit_factor}</td>
    <td data-label="DD maks.">{f.max_drawdown_r} R</td>
    <td data-label="95% interval">{f.expectancy_ci95 ? `${f.expectancy_ci95[0]} s.d. ${f.expectancy_ci95[1]} R` : "—"}</td></>;
  return <Panel title="Backtest historis · data terkoreksi" icon={<Archive size={18} />} aside={<Badge kind="bad">Tidak lolos</Badge>}>
    {!corrected ? <p className="text-sm text-secondary-foreground">Hasil koreksi belum tersedia.</p> : <>
      <Note>Simulasi historis, bukan hasil akun. Tidak ada strategi yang lolos kriteria penerimaan.</Note>
      {TIMEFRAMES.map((frame) => <div key={frame} className="mt-5">
        <h3 className="mb-2 font-semibold text-primary">{frame}</h3>
        <div className="overflow-x-auto"><table className="gm-table">
          <caption className="sr-only">Hasil terkoreksi {frame}</caption>
          <thead><tr>{["Strategi", "Transaksi", "Menang", "R / entri", "PF", "DD maks.", "95% interval"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
          <tbody><tr><td data-label="Strategi">Baseline · 2022–25</td>{cells(corrected.timeframes[frame].baseline)}</tr>
            <tr><td data-label="Strategi">{corrected.timeframes[frame].candidate.name} · 2022–25</td>{cells(corrected.timeframes[frame].candidate)}</tr>
            <tr><td data-label="Strategi">Kandidat · gabungan luar sampel + 2026</td>{cells(corrected.timeframes[frame].candidate_oos)}</tr></tbody>
        </table></div>
      </div>)}
      <p className="mt-3 text-xs text-secondary-foreground">Baris 2022–25 membandingkan periode yang sama. Gabungan luar sampel termasuk uji 2026.</p>
      <p className="mt-4 text-sm text-amber-200">Koreksi: 83 hari bar per jam tanpa spread tersimpan sebagai M1 dikeluarkan. Hasil uji 2026 tetap; keputusan tidak berubah.</p>
      <Disclosure title="Metode dan angka terbitan awal" summary="Arsip · buka untuk membandingkan">
        <p className="mb-3 text-xs text-secondary-foreground">Sumber koreksi: {corrected.source}. Arsip awal tetap seperti terbit; angka historis di atas memakai data karantina.</p>
        {research && TIMEFRAMES.map((frame) => <div key={frame} className="mt-4">
          <h3 className="mb-2 font-semibold">{frame} · arsip awal</h3>
          <div className="overflow-x-auto"><table className="gm-table"><thead><tr>{["Strategi", "Transaksi", "Menang", "R / entri", "PF", "DD maks.", "95% interval"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
            <tbody><tr><td data-label="Strategi">Baseline 2022–25</td>{cells(research.timeframes[frame].baseline_2022_2025)}</tr>
              <tr><td data-label="Strategi">Kandidat · gabungan luar sampel</td>{cells(research.timeframes[frame].best_rejected.pooled_oos)}</tr></tbody></table></div>
        </div>)}
      </Disclosure>
    </>}
  </Panel>;
}

function Forward({ shadow, loading }: { shadow: Shadow | null; loading: boolean }) {
  const control = shadow?.control;
  const candidate = shadow?.candidate;
  const metric = (row: typeof control, name: string, suffix = "") => row?.metrics[name] === undefined ? "Belum tersedia" : `${row.metrics[name].toFixed(name === "pf" ? 2 : 3)}${suffix}`;
  return <Panel title="Shadow Research · H1" icon={<Telescope size={18} />} aside={<Badge kind="warn">Simulasi · tanpa order</Badge>}>
    <p className="text-sm text-secondary-foreground">Baseline kanonik dibandingkan dengan MTF Breakout yang dibekukan. Simulasi tanpa order broker; tidak ada keputusan PASS sementara.</p>
    {loading ? <p role="status" className="mt-4 text-sm">Memuat data shadow…</p> : !shadow || shadow.state === "UNAVAILABLE" ?
      <p className="mt-4 text-sm text-amber-200">Data shadow tidak tersedia untuk akun atau perangkat ini.</p> : shadow.state === "INTEGRITY_ERROR" ?
      <p role="alert" className="mt-4 text-sm text-red-300">Integritas shadow bermasalah. Angka pengamatan ditahan.</p> : <>
      {shadow.state === "STALE" && <p role="status" className="mt-4 text-sm text-amber-200">Data collector terlambat; angka terakhir di bawah bukan kondisi terkini.</p>}
      <p role="status" className="mt-4 text-sm text-amber-200">{shadow.validation_state === "INSUFFICIENT_DATA" ? "Bukti belum cukup untuk validasi." : shadow.validation_state === "AWAITING_VERDICT" ? "Batas pengamatan tercapai; menunggu verdict resmi." : shadow.validation_state === "VERDICT_SEALED" ? "Verdict resmi telah tersegel." : "Status validasi belum tersedia."}</p>
      <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Figure label="Hari teramati" value={`${Math.floor(shadow.observed_days ?? 0)} / ${shadow.minimum_days}`} />
        <Figure label="Trade kandidat selesai" value={`${candidate?.closed_trades ?? 0} / ${shadow.minimum_closed_trades}`} />
        <Figure label="Update terakhir" value={shadow.last_update_utc ? `${wib(shadow.last_update_utc)} WIB` : "Belum tersedia"} />
        <Figure label="Celah data" value={shadow.gaps ?? "Belum tersedia"} />
      </dl>
      <div className="mt-5 overflow-x-auto"><table className="gm-table"><caption className="sr-only">Perbandingan shadow H1</caption>
        <thead><tr>{["Bukti", "Catatan", "Trade selesai", "Menang", "R / trade", "PF", "DD maks.", "R kumulatif"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{[["Baseline", control], ["MTF Breakout", candidate]].map(([label, row]) => { const item = row as typeof control; return <tr key={label as string}>
          <td data-label="Bukti">{label as string}</td><td data-label="Catatan">{item?.records ?? "—"}</td>
          <td data-label="Trade selesai">{item?.closed_trades ?? "—"}</td>
          <td data-label="Menang">{item?.metrics.win_rate === undefined ? "Belum tersedia" : `${(item.metrics.win_rate * 100).toFixed(1)}%`}</td><td data-label="R / trade">{metric(item, "exp_r")}</td>
          <td data-label="PF">{metric(item, "pf")}</td><td data-label="DD maks.">{metric(item, "max_dd_r", " R")}</td><td data-label="R kumulatif">{metric(item, "net_r", " R")}</td>
        </tr>; })}</tbody>
      </table></div>
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <div><h3 className="mb-2 text-sm font-semibold">R kumulatif · baseline</h3><Curve title="R kumulatif baseline" unit="R" points={(control?.curve ?? []).map((p) => p.cumulative_r)} /></div>
        <div><h3 className="mb-2 text-sm font-semibold">R kumulatif · kandidat</h3><Curve title="R kumulatif kandidat" unit="R" points={(candidate?.curve ?? []).map((p) => p.cumulative_r)} /></div>
      </div>
      <Disclosure title="Kesehatan dan aturan pengamatan" summary="Lihat integritas, cadangan, dan tenggat">
        <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
          <Figure label="Collector" value={shadow.state === "OK" ? "Sehat" : "Terlambat"} /><Figure label="Integritas ledger" value={shadow.integrity === "VERIFIED" ? "Terverifikasi" : "Belum tersedia"} />
          <Figure label="Cadangan lokal" value={shadow.backup === "VERIFIED" ? "Terverifikasi" : "Belum tersedia"} />
          <Figure label="Data sampai" value={shadow.data_through_utc ? `${wib(shadow.data_through_utc)} WIB` : "—"} />
          <Figure label="Awal pengamatan" value={shadow.window_start_utc ? `${wib(shadow.window_start_utc)} WIB` : "—"} />
          <Figure label="Tenggat beku" value={shadow.deadline_utc ? `${wib(shadow.deadline_utc)} WIB` : "—"} />
        </dl>
        <p className="mt-3 text-xs text-secondary-foreground">Minimum 180 hari dan 100 trade kandidat selesai; keputusan resmi hanya dari verdict tersegel. Cadangan lokal masih perlu salinan independen.</p>
        {candidate?.verdict != null && <p className="mt-2 text-sm">Verdict resmi tersedia: {String((candidate.verdict as { decision?: string }).decision ?? "tersegel")}</p>}
      </Disclosure>
    </>}
  </Panel>;
}
