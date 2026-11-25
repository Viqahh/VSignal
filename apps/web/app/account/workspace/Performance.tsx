"use client";

import { Archive, FlaskConical, Landmark, Radar, Telescope } from "lucide-react";
import { Badge } from "../../gold/ui";
import { TIMEFRAMES, type Dashboard, type PerTimeframePerformance, type ResearchFigures, type Timeframe } from "../types";
import { label, text } from "./labels";
import { Figure, Note, Panel, signed } from "./parts";

type Row = Pick<PerTimeframePerformance, "closed_trades" | "wins" | "losses" | "targets" | "stops" | "net" | "win_rate" | "blocked">;

/** One class's own figures, or nothing. A figure without a class is never given one. */
function rowFor(row: PerTimeframePerformance, mode: string): Row | null {
  return row.by_account_mode?.[mode] ?? (row.account_mode === mode && row.closed_trades !== null ? row : null);
}

export function Performance({ performance }: { performance: Dashboard["performance"] }) {
  const recorded = new Set([...TIMEFRAMES.flatMap((frame) => {
    const row = performance.by_timeframe[frame];
    return [...Object.keys(row.by_account_mode ?? {}), ...(row.account_mode ? [row.account_mode] : [])];
  }), ...(performance.by_profile ?? []).map((row) => row.account_mode)]);
  const modes = ["SIMULATED", "MT5_DEMO", ...[...recorded].filter((mode) => mode !== "SIMULATED" && mode !== "MT5_DEMO")];
  const unclassed = TIMEFRAMES.filter((frame) => {
    const row = performance.by_timeframe[frame];
    return !row.account_mode && !Object.keys(row.by_account_mode ?? {}).length && Number(row.closed_trades) > 0;
  });
  return (
    <div className="grid min-w-0 gap-4">
      <Note>
        <strong className="text-foreground">Empat jenis bukti tidak pernah digabung:</strong> simulasi, MT5 Demo, backtest historis,
        dan shadow. <span>{text(performance.boundary)}</span>
      </Note>
      {modes.map((mode) => <Executed key={mode} mode={mode} performance={performance} />)}
      {unclassed.length > 0 && <Panel title="Kelas tidak dicatat" icon={<Archive size={18} />}>
        <p className="text-sm text-secondary-foreground">
          {unclassed.map((frame) => `${frame}: ${performance.by_timeframe[frame].closed_trades} transaksi`).join(" · ")} tanpa kelas
          bukti; tidak dimasukkan ke simulasi maupun MT5 Demo.
        </p>
      </Panel>}
      <Historical performance={performance} />
      <Panel title="Riset shadow (pencatatan maju)" icon={<Telescope size={18} />} aside={<Badge>Belum terintegrasi</Badge>}>
        <p className="text-sm text-secondary-foreground">
          Hasil shadow dicatat terpisah tanpa order dan belum tersedia melalui API aplikasi ini, jadi tidak ada angka yang ditampilkan.
        </p>
      </Panel>
      <Panel title="Cakupan pemantauan" icon={<Radar size={18} />}>
        <div className="grid gap-4 sm:grid-cols-2">
          {TIMEFRAMES.map((frame) => {
            const coverage = performance.by_timeframe[frame].coverage;
            return <div key={frame} className="min-w-0">
              <h3 className="mb-2 text-sm font-semibold">{frame}</h3>
              <dl className="grid grid-cols-3 gap-3">
                <Figure label="Siklus tercatat" value={coverage.cycles_recorded} />
                <Figure label="Terverifikasi" value={coverage.verified} />
                <Figure label="Terlewat" value={coverage.missed} />
              </dl>
              <p className="mt-2 text-xs text-secondary-foreground">Cakupan: {text(coverage.window)}. Ini kualitas data, bukan hasil trading.</p>
            </div>;
          })}
        </div>
      </Panel>
    </div>
  );
}

function Executed({ mode, performance }: { mode: string; performance: Dashboard["performance"] }) {
  const demo = mode === "MT5_DEMO";
  const simulated = mode === "SIMULATED";
  const rows = TIMEFRAMES.map((frame) => [frame, rowFor(performance.by_timeframe[frame], mode)] as [Timeframe, Row | null]);
  const total = rows.reduce((sum, [, row]) => sum + Number(row?.closed_trades ?? 0), 0);
  const profiles = (performance.by_profile ?? []).filter((row) => row.account_mode === mode);
  return (
    <Panel title={demo ? "Eksekusi MT5 Demo" : simulated ? "Eksekusi simulasi" : `Kelas ${label(mode)}`}
      icon={demo ? <Landmark size={18} /> : <FlaskConical size={18} />}
      aside={<Badge>{total === 0 ? "Belum ada transaksi selesai" : `n = ${total} transaksi`}</Badge>}>
      <p className="mb-4 text-xs text-secondary-foreground">
        {demo ? "Order nyata di akun Demo dengan kuitansi broker." : simulated ? "Adaptor offline; tidak ada order ke broker." : "Kelas lain yang tercatat di ledger."}
        {" "}Periode: ledger akun ini, maksimal 500 order terakhir.
      </p>
      <div className="grid gap-4 md:grid-cols-2">
        {rows.map(([frame, row]) => (
          <div key={frame} role="group" aria-label={`${frame} ${mode}`} className="min-w-0 rounded-lg border border-border bg-background p-4">
            <h3 className="mb-3 text-sm font-semibold">{frame}</h3>
            {!row ? <p className="text-sm text-secondary-foreground">Belum ada hasil tercatat.</p> : <>
              <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                <Figure label="Transaksi selesai" value={row.closed_trades ?? 0} />
                <Figure label="Menang / kalah" value={`${row.wins} / ${row.losses}`} />
                <Figure label="Target / stop" value={`${row.targets} / ${row.stops}`} />
                <Figure label="Net" value={row.net ?? "—"} tone={signed(row.net)} />
                <Figure label="Rasio menang" value={row.win_rate ? `${row.win_rate}%` : "—"} />
                <Figure label="Niat terblokir" value={row.blocked ?? 0} />
              </dl>
              <p className="mt-3 text-xs text-secondary-foreground">
                {Number(row.closed_trades) < 30 ? `Sampel ${row.closed_trades ?? 0} transaksi terlalu kecil untuk disebut kinerja.` : `Sampel ${row.closed_trades} transaksi.`}
              </p>
            </>}
          </div>
        ))}
      </div>
      {profiles.length > 0 && <div className="mt-4">
        <h3 className="mb-2 text-sm font-semibold">Per profil</h3>
        <table className="gm-table">
          <caption className="sr-only">Hasil {label(mode)} per profil</caption>
          <thead><tr>{["Profil", "TF", "Selesai", "Menang", "Net"].map((name) => <th key={name} scope="col">{name}</th>)}</tr></thead>
          <tbody>{profiles.map((row) => <tr key={`${row.profile}${row.timeframe}`}>
            <td data-label="Profil">{label(row.profile)}</td><td data-label="TF">{row.timeframe}</td>
            <td data-label="Selesai">{row.closed_trades}</td><td data-label="Menang">{row.wins}</td><td data-label="Net">{row.net}</td>
          </tr>)}</tbody>
        </table>
      </div>}
    </Panel>
  );
}

function Historical({ performance }: { performance: Dashboard["performance"] }) {
  const research = performance.research;
  const cells = (f: ResearchFigures) => <>
    <td data-label="Entri">{f.trades}</td><td data-label="Menang">{f.win_rate_pct}%</td>
    <td data-label="R / entri">{f.expectancy_r}</td><td data-label="PF">{f.profit_factor}</td>
    <td data-label="DD maks.">{f.max_drawdown_r} R</td></>;
  return (
    <Panel title="Backtest historis" icon={<Archive size={18} />}
      aside={research && <Badge kind="bad">{label(research.verdict)}</Badge>}>
      {!research ? <p className="text-sm text-secondary-foreground">Ringkasan riset tidak tersedia.</p> : <>
        <p className="text-sm text-amber-200">
          Tidak ada strategi yang lulus kriteria. Filter regime/berita, break-even dan trailing tidak disediakan karena tidak tervalidasi.
        </p>
        <p className="mt-1 text-xs text-secondary-foreground">
          Simulasi dengan asumsi biaya; bukan hasil akun. Periode uji akhir: {research.holdout.replace("..", " s.d. ")}.
        </p>
        {research.data_quality && <p role="note" className="mt-2 text-xs text-amber-200">
          Peringatan data: angka 2022–2025 dan gabungan luar sampel memuat bar per jam tanpa spread yang tersimpan
          sebagai M1 ({research.data_quality.interval.replace("..", " s.d. ")}). Angka di bawah tetap seperti terbitan awal.
          {" "}Koreksi SL 4 / TP 6: {TIMEFRAMES.map((frame) =>
            `${frame} ${research.data_quality!.corrected_baseline_expectancy_r[frame]} R`).join(", ")}.
          {" "}Uji 2026 bersih{research.data_quality.verdict_changed ? "." : "; hasil akhir tidak berubah."}
        </p>}
        {TIMEFRAMES.map((frame) => {
          const r = research.timeframes[frame];
          const lines: [string, string, ResearchFigures][] = [
            ["SL 4 / TP 6", "2022–2025", r.baseline_2022_2025], ["SL 4 / TP 6", "2026", r.baseline_holdout_2026],
            ["Jarak profil", "2022–2025", r.preset_distances_2022_2025],
            [`${r.best_rejected.name} (DITOLAK)`, "2026", r.best_rejected.holdout_2026],
            [`${r.best_rejected.name} (DITOLAK)`, "Gabungan luar sampel", r.best_rejected.pooled_oos],
          ];
          return <div key={frame} className="mt-5">
            <h3 className="mb-2 text-sm font-semibold">{frame}</h3>
            <table className="gm-table">
              <caption className="sr-only">Backtest historis {frame}</caption>
              <thead><tr>{["Aturan", "Periode", "Entri", "Menang", "R / entri", "PF", "DD maks."].map((name) => <th key={name} scope="col">{name}</th>)}</tr></thead>
              <tbody>{lines.map(([rule, period, figures]) => <tr key={rule + period}>
                <td data-label="Aturan">{rule}</td><td data-label="Periode">{period}</td>{cells(figures)}</tr>)}</tbody>
            </table>
          </div>;
        })}
      </>}
    </Panel>
  );
}
