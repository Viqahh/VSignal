"use client";

import { Bell, Inbox, Smartphone } from "lucide-react";
import { Badge } from "../../gold/ui";
import { ALERT_KINDS, type Dashboard } from "../types";
import type { Act } from "./AutoTrading";
import { label, text, wib } from "./labels";
import { Field, input, Note, Panel, secondary } from "./parts";

const GROUPS: { title: string; kinds: readonly (typeof ALERT_KINDS)[number][] }[] = [
  { title: "Sinyal & pemantauan", kinds: ["SIGNAL_ELIGIBLE", "MONITORING_DEGRADED", "MONITORING_STOPPED", "AGENT_NOT_REPORTING"] },
  { title: "Eksekusi", kinds: ["EXECUTION_FILLED", "EXECUTION_REJECTED", "POSITION_CLOSED_TARGET", "POSITION_CLOSED_STOP"] },
  { title: "Keamanan", kinds: ["RISK_LIMIT_REACHED", "KILL_SWITCH_ENGAGED"] },
];

export function Alerts({ alerts, busy, act, mobileId, setMobileId, onMobile }: {
  alerts: Dashboard["alerts"]; busy: boolean; act: Act;
  mobileId: string; setMobileId: (value: string) => void; onMobile: (enabled: boolean) => void;
}) {
  return (
    <div className="grid min-w-0 gap-4 lg:grid-cols-2">
      <div className="lg:col-span-2"><Note>
        <strong className="text-foreground">{label(alerts.delivery.state)}.</strong> {text(alerts.delivery.detail)}
      </Note></div>
      <Panel title="Jenis peringatan yang dicatat" icon={<Bell size={18} />}
        aside={<Badge>{alerts.opted_in.length} dari {ALERT_KINDS.length} aktif</Badge>}>
        <div className="grid gap-5">
          {GROUPS.map((group) => (
            <fieldset key={group.title}>
              <legend className="mb-1 text-xs font-semibold text-secondary-foreground">{group.title}</legend>
              {group.kinds.map((kind) => {
                const on = alerts.opted_in.includes(kind);
                return (
                  <label key={kind} className="flex min-h-11 cursor-pointer items-center gap-3 border-b border-border text-sm">
                    <span className="flex-1">{label(kind)}</span>
                    <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={on} disabled={busy}
                      onChange={() => act("alerts-opt", { kind, enabled: !on },
                        `Pencatatan "${label(kind)}" ${on ? "dimatikan" : "diaktifkan"}.`)} />
                  </label>
                );
              })}
            </fieldset>
          ))}
        </div>
      </Panel>
      <div className="flex min-w-0 flex-col gap-4">
        <Panel title="MT5 Mobile" icon={<Smartphone size={18} />}
          aside={<Badge>{alerts.mobile?.enabled ? "Disiapkan, pengiriman nonaktif" : "Belum disiapkan"}</Badge>}>
          <p className="text-sm text-secondary-foreground">
            Siapkan MetaQuotes ID milik Anda untuk peringatan seluler. Pengiriman tetap nonaktif sampai persetujuan dan uji penerimaan pada perangkat.
          </p>
          {alerts.mobile?.id_suffix && <p className="mt-2 text-sm">ID tersimpan: ••••{alerts.mobile.id_suffix}</p>}
          <div className="mt-3"><Field label="MetaQuotes ID">
            <input type="password" autoComplete="off" value={mobileId} className={input} onChange={(event) => setMobileId(event.target.value)} />
          </Field></div>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className={secondary} disabled={busy || mobileId.length < 6} onClick={() => onMobile(true)}>Siapkan ID</button>
            <button type="button" className={secondary} disabled={busy || !alerts.mobile?.enabled} onClick={() => onMobile(false)}>Hapus ID</button>
          </div>
        </Panel>
        <Panel title="Peringatan terbaru" icon={<Inbox size={18} />}>
          <ul className="m-0 list-none divide-y divide-border p-0 text-sm">
            {alerts.recent.map((alert) => (
              <li key={alert.id} className="py-3 first:pt-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge kind={alert.severity === "INFO" ? "flat" : "warn"}>{label(alert.severity)}</Badge>
                  <span className="min-w-0 break-words font-medium">{label(alert.kind)}</span>
                </div>
                <p className="mt-1 break-words" lang="en">{alert.subject}</p>
                <p className="mt-1 break-words text-secondary-foreground" lang="en">{alert.detail}</p>
                <p className="mt-1 text-xs text-secondary-foreground">{wib(alert.created_utc)} WIB · {label(alert.delivery)}{alert.last_error ? ` · ${alert.last_error}` : ""}</p>
              </li>
            ))}
            {alerts.recent.length === 0 && <li className="text-secondary-foreground">
              Belum ada peringatan. Aktifkan jenis peringatan yang ingin dicatat.</li>}
          </ul>
        </Panel>
      </div>
    </div>
  );
}
