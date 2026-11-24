"use client";

import { Activity, Play, RefreshCw, Square } from "lucide-react";
import { Badge } from "../../gold/ui";
import { TIMEFRAMES, type Dashboard, type Monitoring as MonitoringItem } from "../types";
import type { Act } from "./AutoTrading";
import { badge, label, text, wib } from "./labels";
import { Figure, gold, Note, Panel, secondary } from "./parts";

const approved = (item: MonitoringItem) => item.approval?.active === true;
/** Without a current approval nothing is observed, whatever the switch says. */
export const monitoringState = (item: MonitoringItem): string => approved(item) ? item.state : "BLOCKED";

export function Monitoring({ dashboard, busy, act }: { dashboard: Dashboard; busy: boolean; act: Act }) {
  const live = dashboard.agents.some((agent) => agent.state === "LIVE");
  return (
    <div className="grid min-w-0 gap-4">
      <p className="text-sm text-secondary-foreground">
        Pemantauan mengamati candle dan mencatat analisis. Ia tidak mengirim order; entri diatur terpisah di Auto Trading.
        {" "}Host: <strong className="text-foreground">{live ? "melapor" : "tidak melapor"}</strong>.
      </p>
      <div className="grid min-w-0 gap-4 xl:grid-cols-2">
        {TIMEFRAMES.map((frame) => {
          const item = dashboard.monitoring[frame];
          const ok = approved(item);
          const state = monitoringState(item);
          const decision = item.decision;
          return (
            <Panel key={frame} title={`Pemantauan ${frame}`} icon={<Activity size={18} />}
              aside={<Badge kind={badge(state)}>{label(state)}</Badge>}>
              {!ok ? <Note tone="warn">
                <strong>Otorisasi {frame} diperlukan; pemantauan tidak aktif.</strong>{" "}
                {dashboard.synthetic_deployment ? "Pasang persetujuan sintetis untuk mencoba."
                  : "Mulai sesi pemantauan dari VSignal.app. Halaman ini tidak dapat membuat izin."}
              </Note> : <p className="text-sm text-secondary-foreground">{text(item.detail)}</p>}
              {item.state === "DEGRADED" && <div className="mt-3"><Note tone="warn" role="status">
                {item.capture
                  ? "Candle broker sudah diterima secara lokal. Pemetaan waktu broker dan pembanding belum diverifikasi; tidak ada keputusan atau entri otomatis."
                  : live
                    ? "Host saat ini melapor. Status ini berasal dari siklus verifikasi terakhir yang gagal; periksa waktu dan alasannya di riwayat. Verifikasi baru diperlukan sebelum entri otomatis."
                    : "Tidak ada host yang melapor dalam 5 menit terakhir. Pemantauan tidak menerima pengamatan baru; periksa agen pada halaman Akun & Host."}
              </Note></div>}
              <div role="group" aria-label={`Kontrol pemantauan ${frame}`} className="mt-4 flex flex-wrap gap-2">
                <button type="button" className={gold} disabled={busy || item.enabled || !ok}
                  onClick={() => act("monitoring", { timeframe: frame, enabled: true },
                    `Pemantauan otomatis ${frame} aktif. Agen pada host Anda melakukan pengamatan.`)}>
                  <Play size={16} aria-hidden="true" />Mulai pemantauan otomatis</button>
                <button type="button" className={secondary} disabled={busy || !item.enabled} aria-label={`Hentikan pemantauan ${frame}`}
                  onClick={() => act("monitoring", { timeframe: frame, enabled: false }, `Pemantauan otomatis ${frame} nonaktif.`)}>
                  <Square size={16} aria-hidden="true" />Hentikan</button>
                {!dashboard.synthetic_deployment && <button type="button" className={secondary} disabled={busy || !ok}
                  onClick={() => act(`check-now?timeframe=${frame}`, {}, `${frame} diperiksa ulang.`)}>
                  <RefreshCw size={16} aria-hidden="true" />Periksa sekarang</button>}
                {dashboard.synthetic_deployment && !ok && <button type="button" className={secondary} disabled={busy}
                  onClick={() => act("approval-synthetic", { timeframe: frame }, `Persetujuan sintetis berlabel untuk ${frame} terpasang.`)}>
                  Pasang persetujuan sintetis</button>}
              </div>
              <dl className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-3">
                <Figure label="Keputusan terakhir" value={label(decision?.direction)}
                  tone={decision?.direction === "BUY" ? "positive" : decision?.direction === "SELL" ? "negative" : undefined}
                  note={decision?.reason ? label(decision.reason) : "Belum ada keputusan"} />
                <Figure label="Verifikasi" value={label(decision?.verification)}
                  note={decision?.bar_open_utc ? `candle ${wib(decision.bar_open_utc)} WIB` : "Belum ada candle"} />
                <Figure label="Harga masuk analisis" value={decision?.entry ?? "—"}
                  note={decision?.quote_eligibility ? `kelayakan harga: ${label(decision.quote_eligibility)}` : undefined} />
                <Figure label="Pemeriksaan terakhir" value={decision?.checked_at_utc ? `${wib(decision.checked_at_utc)} WIB` : "—"} />
                <Figure label={item.capture ? "Data pembanding" : "Data pasar"}
                  value={label(dashboard.market_data.provenance ?? dashboard.market_data.state)}
                  note={dashboard.market_data.detail ?? "Setiap keputusan mencatat asal data"} />
                <Figure label="Persetujuan" value={ok ? "Aktif" : "Tidak ada"}
                  note={item.approval?.approval_id ? `${item.approval.approval_id}${item.approval.valid_until_utc
                    ? ` · berakhir ${wib(item.approval.valid_until_utc)} WIB` : ""}` : "Belum ada persetujuan untuk timeframe ini"} />
              </dl>
              {item.capture && <dl aria-label={`Data broker ${frame}`} className="mt-4 grid grid-cols-2 gap-4 rounded-lg border border-border bg-background p-4 sm:grid-cols-3">
                <Figure label="Candle selesai (waktu broker)" value={item.capture.closed_open_server} />
                <Figure label="Tick (waktu broker)" value={item.capture.tick_time_server} />
                <Figure label="Basis harga" value={item.capture.chart_price_basis ?? "belum diketahui"} />
                <Figure label="Spread" value={item.capture.spread} />
                <Figure label="Diterima host" value={item.capture.host_observed_after_utc ? `${wib(item.capture.host_observed_after_utc)} WIB` : "belum diketahui"} />
                <Figure label="Kesegaran tick terhadap UTC" value="belum terverifikasi" />
              </dl>}
              <h3 className="mb-2 mt-5 text-sm font-semibold">Riwayat siklus</h3>
              {(item.cycles ?? []).length === 0
                ? <p className="text-sm text-secondary-foreground">Belum ada siklus yang tercatat untuk timeframe ini.</p>
                : <table className="gm-table">
                  <caption className="sr-only">Siklus pemantauan {frame} tercatat</caption>
                  <thead><tr>{["Candle (WIB)", "Verifikasi", "Arah", "Alasan"].map((name) => <th key={name} scope="col">{name}</th>)}</tr></thead>
                  <tbody>{item.cycles!.slice(0, 12).map((cycle) => <tr key={`${cycle.bar_open_utc}-${cycle.recorded_utc}`}>
                    <td data-label="Candle (WIB)">{wib(cycle.bar_open_utc)}</td>
                    <td data-label="Verifikasi"><Badge kind={badge(cycle.verification)}>{label(cycle.verification)}</Badge></td>
                    <td data-label="Arah">{label(cycle.direction)}</td>
                    <td data-label="Alasan" className="text-secondary-foreground">{label(cycle.reason)}</td>
                  </tr>)}</tbody>
                </table>}
            </Panel>
          );
        })}
      </div>
    </div>
  );
}
