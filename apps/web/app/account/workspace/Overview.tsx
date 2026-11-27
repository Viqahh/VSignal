"use client";

import { Activity, ArrowRight, Briefcase, Landmark, Zap } from "lucide-react";
import { Badge } from "../../gold/ui";
import { TIMEFRAMES, type Dashboard } from "../types";
import { badge, label, text, wib } from "./labels";
import { monitoringState } from "./Monitoring";
import { Figure, Panel, secondary, signed } from "./parts";
import { executionState, OwnerPolicy, RiskToday, StateChain } from "./Risk";

export type TabId = "overview" | "monitoring" | "auto-trading" | "kinerja" | "peringatan";

export function Overview({ dashboard, go }: { dashboard: Dashboard; go: (tab: TabId) => void }) {
  const { execution, monitoring } = dashboard;
  const account = execution.connected_account ?? execution.account;
  const floating = execution.connected_account ? execution.connected_unrealized_pl : execution.unrealized_pl;
  const positions: Record<string, string>[] = execution.connected_account ? execution.connected_positions : execution.positions;
  const days = Object.entries(execution.day.by_account_mode ?? {});
  const link = (tab: TabId, name: string) =>
    <button type="button" className={`${secondary} !px-3`} onClick={() => go(tab)}>{name}<ArrowRight size={15} aria-hidden="true" /></button>;
  return (
    <div className="grid min-w-0 gap-4 lg:grid-cols-2">
      <Panel title="Broker" icon={<Landmark size={18} />}
        aside={<Badge kind={account ? "good" : "flat"}>{account ? "Terhubung" : "Tidak terhubung"}</Badge>}>
        <dl className="grid grid-cols-2 gap-4">
          <Figure label="Mode akun" value={label(execution.connection.kind)} note={account?.server ?? undefined} />
          <Figure label="Saldo" value={account?.balance ?? "—"} />
          <Figure label="Ekuitas" value={account?.equity ?? "—"} />
          <Figure label="P/L berjalan" value={floating ?? "—"} tone={signed(floating)} />
        </dl>
        {!account && <p className="mt-3 text-sm text-secondary-foreground">
          {text(execution.unavailable_detail) || "Belum ada akun terhubung."}</p>}
        {execution.connected_account && execution.settings.mode === "SIMULATED" && <p className="mt-3 text-xs text-secondary-foreground">
          Angka di atas dari akun broker baca saja; entri berjalan di simulasi.</p>}
      </Panel>

      <Panel title="Auto Trading" icon={<Zap size={18} />}
        aside={<Badge kind={badge(executionState(execution))}>{label(executionState(execution))}</Badge>}>
        <p className="mb-3 text-sm text-secondary-foreground">
          Mode {label(execution.settings.mode)} · profil {label(execution.settings.strategy_profile ?? "CUSTOM")} · timeframe {execution.settings.auto_timeframes.join(", ")}
          {execution.kill_switch ? " · penghentian darurat aktif" : ""}
          {execution.status ? ` — ${text(execution.status.reason)}` : ""}
        </p>
        <StateChain execution={execution} />
        <div className="mt-4 flex flex-wrap gap-2">{link("auto-trading", "Atur Auto Trading")}{link("kinerja", "Lihat kinerja")}</div>
      </Panel>

      <Panel title="Pemantauan & sinyal terbaru" icon={<Activity size={18} />} className="lg:col-span-2"
        aside={link("monitoring", "Buka Monitoring")}>
        <div className="grid gap-4 md:grid-cols-2">
          {TIMEFRAMES.map((frame) => {
            const item = monitoring[frame];
            const direction = item.decision?.direction;
            return (
              <div key={frame} role="group" aria-label={`Ringkasan ${frame}`} className="min-w-0 rounded-lg border border-border bg-background p-4">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold">{frame}</h3>
                  <Badge kind={badge(monitoringState(item))}>{label(monitoringState(item))}</Badge>
                </div>
                <dl className="grid grid-cols-2 gap-3">
                  <Figure label="Sinyal terakhir" value={label(direction)}
                    tone={direction === "BUY" ? "positive" : direction === "SELL" ? "negative" : undefined} />
                  <Figure label="Verifikasi" value={label(item.decision?.verification)} />
                  <Figure label="Harga masuk analisis" value={item.decision?.entry ?? "—"} />
                  <Figure label="Diperiksa" value={item.decision?.checked_at_utc ? `${wib(item.decision.checked_at_utc)} WIB` : "—"} />
                </dl>
              </div>
            );
          })}
        </div>
        <p className="mt-3 text-xs text-secondary-foreground">
          Data pasar: {label(dashboard.market_data.provenance ?? dashboard.market_data.state)}
          {dashboard.market_data.state !== "AVAILABLE" && dashboard.market_data.detail ? ` — ${dashboard.market_data.detail}` : ""}
          {" · "}Host {dashboard.agents.some((agent) => agent.state === "LIVE") ? "melapor" : "tidak melapor"}.
          Sinyal adalah keputusan terakhir yang tercatat, bukan rekomendasi entri.
        </p>
      </Panel>

      <RiskToday execution={execution} />
      <OwnerPolicy execution={execution} />

      <Panel title="Posisi terbuka" icon={<Briefcase size={18} />} className="lg:col-span-2"
        aside={<Badge>{positions.length} posisi</Badge>}>
        <dl className="mb-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Figure label="Posisi Victory AI terbuka" value={execution.positions.length} />
          {execution.connected_account && <Figure label="Posisi broker" value={execution.connected_positions.length} />}
          {days.length === 0 && <>
            <Figure label="Entri hari ini" value={String(execution.day.entries ?? 0)} />
            <Figure label="Hasil hari ini" value={String(execution.day.realized ?? "0.00")} tone={signed(execution.day.realized)} />
          </>}
          {days.map(([mode, item]) => <Figure key={mode} label={`Hari ini · ${label(mode)}`} value={item.realized} tone={signed(item.realized)}
            note={`${item.entries} entri, target ${item.targets} / stop ${item.stops}`} />)}
        </dl>
        {positions.length === 0 ? <p className="text-sm text-secondary-foreground">Tidak ada posisi terbuka.</p>
          : <table className="gm-table">
            <caption className="sr-only">Posisi terbuka akun broker</caption>
            <thead><tr>{["Tiket", "Arah", "Lot", "Harga masuk"].map((name) => <th key={name} scope="col">{name}</th>)}</tr></thead>
            <tbody>{positions.map((position) => <tr key={position.ticket}>
              <td data-label="Tiket">{position.ticket}</td><td data-label="Arah">{position.direction}</td>
              <td data-label="Lot">{position.lot}</td><td data-label="Harga masuk">{position.entry}</td>
            </tr>)}</tbody>
          </table>}
      </Panel>
    </div>
  );
}
