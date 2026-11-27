"use client";

import { useState } from "react";
import { Bell, Inbox, Send, Smartphone } from "lucide-react";
import { Badge, focusRing } from "../../gold/ui";
import { ALERT_KINDS, type Dashboard, type Timeframe } from "../types";
import type { Act } from "./AutoTrading";
import { label, text, wib } from "./labels";
import { Confirm, Field, input, Note, Panel, secondary, Select } from "./parts";

type Kind = (typeof ALERT_KINDS)[number];
const GROUPS: { id: string; title: string; kinds: readonly Kind[] }[] = [
  { id: "signal", title: "Sinyal", kinds: ["SIGNAL_ELIGIBLE", "BROKER_SIGNAL_OBSERVED", "SIGNAL_EXPIRED", "NO_TRADE_SUMMARY"] },
  { id: "monitoring", title: "Pemantauan", kinds: ["MONITORING_STARTED", "MONITORING_STOPPED", "MONITORING_DEGRADED",
    "MONITORING_RECOVERED", "CANDLE_MISSED", "BROKER_DATA_STALE", "AGENT_NOT_REPORTING", "SESSION_EXPIRED",
    "TERMINAL_DISCONNECTED", "TERMINAL_RECOVERED"] },
  { id: "execution", title: "Eksekusi", kinds: ["EXECUTION_FILLED", "EXECUTION_REJECTED", "EXECUTION_UNCERTAIN",
    "AUTO_TRADING_STARTED", "AUTO_TRADING_STOPPED",
    "POSITION_CLOSED_TARGET", "POSITION_CLOSED_STOP", "POSITION_CLOSED_OTHER"] },
  { id: "risk", title: "Risiko & keamanan", kinds: ["RISK_LIMIT_REACHED", "DAILY_TRADES_REACHED",
    "MAX_POSITIONS_REACHED", "TP_COOLDOWN", "KILL_SWITCH_ENGAGED"] },
];

// What each condition is, and what would clear it.
const GATES: Record<string, { title: string; blocked: string }> = {
  ENGINE_AUTHORIZED: { title: "Otorisasi kirim pada engine",
    blocked: "Nonaktif. Pengiriman memerlukan UAT terkontrol yang disetujui pemilik secara terpisah." },
  NATIVE_GRANT: { title: "Izin pengiriman dari Victory AI app",
    blocked: "Belum berlaku untuk akun ini. Hanya pemilik di Mac ini yang dapat memberikannya di Victory AI, Smart Alerts." },
  DEVICE_PAIRED: { title: "MetaQuotes ID disiapkan", blocked: "Masukkan MetaQuotes ID dari aplikasi MT5 di ponsel Anda." },
  HOST_BOUND: { title: "Host terikat", blocked: "Daftarkan satu host di Akun & Host, lalu siapkan ID lagi." },
  HOST_REPORTING: { title: "Host melapor", blocked: "Host yang terikat sedang tidak melapor." },
  HANDSET_VERIFIED: { title: "Penerimaan di ponsel", blocked: "Belum terbukti. Hanya pesan uji yang boleh dikirim lebih dulu." },
  HOST_AUTHORIZED: { title: "Otorisasi kirim pada host", blocked: "Belum dilaporkan atau nonaktif. Disiapkan oleh panduan di Victory AI." },
  HOST_ID_HELD: { title: "Host memegang ID untuk perangkat ini", blocked: "Diserahkan oleh Victory AI app saat izin pengiriman berlaku. Tombol uji terbuka setelah host melapor." },
  EA_READY: { title: "EA notifikasi dan izin push terminal", blocked: "Menyala sendiri lewat EA Victory AI saat izin pengiriman berlaku; push di terminal (Tools, Options, Notifications) harus aktif." },
};

const PAGE = 20;

export function Alerts({ alerts, agents = [], busy, act, mobileId, setMobileId, onMobile }: {
  alerts: Dashboard["alerts"]; agents?: Dashboard["agents"]; busy: boolean; act: Act;
  mobileId: string; setMobileId: (value: string) => void; onMobile: (enabled: boolean, agentId?: string) => void;
}) {
  const [group, setGroup] = useState("all");
  const [frame, setFrame] = useState("all");
  const [state, setState] = useState("all");
  const [shown, setShown] = useState(PAGE);
  const [host, setHost] = useState("");
  const [ask, setAsk] = useState<"test" | "revoke" | null>(null);

  const readiness = alerts.readiness;
  const paired = !!alerts.mobile?.enabled;
  const hosts = agents.filter((agent) => agent.state !== "REVOKED");
  const unread = alerts.summary.unread ?? 0;
  const kinds = GROUPS.find((item) => item.id === group)?.kinds as readonly string[] | undefined;
  const rows = alerts.recent.filter((alert) =>
    (!kinds || kinds.includes(alert.kind))
    && (frame === "all" || alert.context?.timeframe === frame)
    && (state === "all" || (state === "unread" ? !alert.read_utc : alert.severity !== "INFO")));
  const test = alerts.last_test;
  // A filter change starts from the first page of its own result.
  const filter = (set: (value: string) => void) => (value: string) => { set(value); setShown(PAGE); };

  return (
    <div className="grid min-w-0 gap-4 lg:grid-cols-2">
      <div className="lg:col-span-2"><Note>
        <strong className="text-foreground">{label(alerts.delivery.state)}.</strong> {text(alerts.delivery.detail)}
        {" "}Jenis yang belum diaktifkan tidak dicatat.
      </Note></div>
      <Panel title="Jenis peringatan yang dicatat" icon={<Bell size={18} />}
        aside={<Badge>{alerts.opted_in.length} dari {ALERT_KINDS.length} aktif</Badge>}>
        <div className="grid gap-5">
          <fieldset>
            <legend className="mb-1 text-xs font-semibold text-secondary-foreground">Timeframe</legend>
            <div className="flex flex-wrap gap-x-6">
              {(["M15", "H1"] as Timeframe[]).map((item) => {
                const on = alerts.timeframes?.[item] ?? true;
                return (
                  <label key={item} className="flex min-h-11 cursor-pointer items-center gap-3 text-sm">
                    <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={on} disabled={busy}
                      onChange={() => act("alerts-timeframe", { timeframe: item, enabled: !on },
                        `Peringatan ${item} ${on ? "dimatikan" : "diaktifkan"}. Pemantauan tidak berubah.`)} />
                    {`Peringatan ${item}`}
                  </label>
                );
              })}
            </div>
          </fieldset>
          {GROUPS.map((item) => (
            <fieldset key={item.id}>
              <legend className="mb-1 text-xs font-semibold text-secondary-foreground">{item.title}</legend>
              {item.kinds.map((kind) => {
                const on = alerts.opted_in.includes(kind);
                const proposed = alerts.proposed?.includes(kind) ?? false;
                return (
                  <label key={kind} className="flex min-h-11 cursor-pointer items-center gap-3 border-b border-border text-sm">
                    <span className="flex-1">{label(kind)}{proposed && <span className="block text-xs text-secondary-foreground">Tidak tersedia: kontraknya tidak berlaku</span>}</span>
                    <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={on} disabled={busy || proposed}
                      onChange={() => act("alerts-opt", { kind, enabled: !on },
                        `Pencatatan "${label(kind)}" ${on ? "dimatikan" : "diaktifkan"}.`)} />
                  </label>
                );
              })}
              {item.id === "signal" && <p className="mt-2 text-xs text-secondary-foreground">
                Sinyal memenuhi syarat hanya untuk keputusan berstatus Terverifikasi. Pengamatan broker bersifat pemantauan
                saja: bukan izin eksekusi. Ringkasan NO_TRADE hanya di aplikasi.
              </p>}
            </fieldset>
          ))}
        </div>
      </Panel>
      <div className="flex min-w-0 flex-col gap-4">
        <Panel title="MT5 Mobile" icon={<Smartphone size={18} />}
          aside={<Badge kind={readiness?.state === "READY" ? "good" : "flat"}>
            {readiness?.state === "READY" ? "Siap" : readiness?.handset_verified_at ? "Ponsel terbukti, pengiriman nonaktif"
              : paired ? "ID tersimpan, ponsel belum terbukti" : "Belum disiapkan"}</Badge>}>
          <ol className="mb-3 list-none space-y-1 p-0 text-sm" aria-label="Status MT5 Mobile">
            <li>1. MetaQuotes ID: {paired ? `tersimpan (••••${alerts.mobile?.id_suffix ?? ""})` : "belum"}</li>
            <li>2. Bukti di ponsel: {readiness?.handset_verified_at ? `terkonfirmasi ${wib(readiness.handset_verified_at)} WIB` : "belum"}</li>
            <li>3. Izin pengiriman: {alerts.authorization?.current ? `sampai ${wib(alerts.authorization.valid_until_utc)} WIB` : "tidak ada"}</li>
          </ol>
          <p className="text-sm text-secondary-foreground">
            Siapkan MetaQuotes ID untuk akun broker ini. ID yang sama boleh dipakai di akun lain, atau gunakan ID ponsel lain; pemasangan dan izin tiap akun tetap terpisah. Pengiriman tetap nonaktif sampai persetujuan dan uji penerimaan pada perangkat.
          </p>
          {alerts.mobile?.id_suffix && <p className="mt-2 text-sm">ID tersimpan: ••••{alerts.mobile.id_suffix}
            {readiness?.host && ` · host ${readiness.host}`}</p>}
          <div className="mt-3 grid gap-3">
            <Field label="MetaQuotes ID">
              <input type="password" autoComplete="off" value={mobileId} className={input} onChange={(event) => setMobileId(event.target.value)} />
            </Field>
            {hosts.length > 1 && <Select label="Host terikat" value={host} onChange={setHost}
              options={[{ value: "", label: "Pilih host" }, ...hosts.map((item) => ({ value: item.agent_id, label: item.label }))]} />}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className={secondary} disabled={busy || mobileId.length < 6 || (hosts.length > 1 && !host)}
              onClick={() => onMobile(true, host || undefined)}>Simpan ID</button>
            <button type="button" className={secondary} disabled={busy || !paired} onClick={() => setAsk("revoke")}>Hapus ID</button>
          </div>
        </Panel>
        {readiness && <Panel title="Kesiapan pengiriman" icon={<Send size={18} />}
          aside={<Badge kind={readiness.state === "READY" ? "good" : "warn"}>
            {readiness.state === "READY" ? "Siap" : readiness.state === "DISABLED" ? "Nonaktif" : "Belum siap"}</Badge>}>
          <ul className="m-0 list-none divide-y divide-border p-0 text-sm">
            {readiness.gates.map((gate) => (
              <li key={gate.code} className="flex flex-wrap items-start justify-between gap-2 py-2 first:pt-0">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{GATES[gate.code]?.title ?? gate.code}</span>
                  {gate.state !== "PASS" && <span className="block text-xs text-secondary-foreground">{GATES[gate.code]?.blocked}</span>}
                </span>
                <Badge kind={gate.state === "PASS" ? "good" : gate.state === "BLOCK" ? "warn" : "flat"}>
                  {gate.state === "PASS" ? "Terpenuhi" : gate.state === "BLOCK" ? "Belum" : "Belum diketahui"}</Badge>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm">Izin pengiriman: {alerts.authorization?.current
            ? `${alerts.authorization.scope === "MOBILE_ALERTS_BOUNDED" ? `paling banyak ${alerts.authorization.max_messages} peringatan` : "satu pesan uji"}, sampai ${wib(alerts.authorization.valid_until_utc)} WIB`
            : "tidak ada. Izin hanya diberikan dari Victory AI app"}.</p>
          {test && <p className="mt-3 text-sm">Uji terakhir {wib(test.created_utc)} WIB: {label(test.state)}{test.current_pairing ? "" : " (perangkat sebelumnya)"}.</p>}
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className={secondary} disabled={busy || !readiness.can_test} aria-describedby="mobile-test-note"
              onClick={() => setAsk("test")}>Kirim pesan uji</button>
            {test?.state === "TERMINAL_ACCEPTED_UNVERIFIED" && test.current_pairing && <button type="button" className={secondary} disabled={busy}
              onClick={() => act("alerts-mobile-confirm", { alert_id: test.alert_id }, "Penerimaan di ponsel dicatat.")}>
              Pesan uji tampil di ponsel saya</button>}
          </div>
          <p id="mobile-test-note" className="mt-2 text-xs text-secondary-foreground">
            {readiness.can_test
              ? "Pesan uji tidak memuat data akun atau order. Diterima terminal belum berarti sampai di ponsel."
              : "Pesan uji belum dapat dikirim karena syarat di atas belum terpenuhi. Tidak ada pesan yang keluar dari host ini, dan izin satu pesan tidak terpakai. Buka Victory AI app, Smart Alerts."}
          </p>
        </Panel>}
      </div>
      <Panel className="lg:col-span-2" title="Peringatan terbaru" icon={<Inbox size={18} />}
        aside={<Badge kind={unread ? "warn" : "flat"}>{unread} belum dibaca</Badge>}>
        <div className="mb-4 grid gap-3 sm:grid-cols-3">
          <Select label="Kategori" value={group} onChange={filter(setGroup)}
            options={[{ value: "all", label: "Semua" }, ...GROUPS.map((item) => ({ value: item.id, label: item.title }))]} />
          <Select label="Timeframe peringatan" value={frame} onChange={filter(setFrame)}
            options={[{ value: "all", label: "Semua" }, { value: "M15", label: "M15" }, { value: "H1", label: "H1" }]} />
          <Select label="Status peringatan" value={state} onChange={filter(setState)}
            options={[{ value: "all", label: "Semua" }, { value: "unread", label: "Belum dibaca" }, { value: "important", label: "Peringatan & kritis" }]} />
        </div>
        <button type="button" className={`${secondary} mb-3`} disabled={busy || !unread}
          onClick={() => act("alerts-read", { read: true }, "Semua peringatan ditandai sudah dibaca.")}>Tandai semua dibaca</button>
        <ul className="m-0 list-none divide-y divide-border p-0 text-sm">
          {rows.slice(0, shown).map((alert) => (
            <li key={alert.id} className="py-3 first:pt-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge kind={alert.severity === "CRITICAL" ? "bad" : alert.severity === "INFO" ? "flat" : "warn"}>{label(alert.severity)}</Badge>
                {alert.context?.evidence && <Badge>{label(alert.context.evidence)}</Badge>}
                <span className={`min-w-0 break-words ${alert.read_utc ? "" : "font-semibold"}`}>{label(alert.kind)}</span>
                {!alert.read_utc && <span className="text-xs text-primary">Baru</span>}
              </div>
              <p className="mt-1 break-words" lang={alert.kind === "BROKER_SIGNAL_OBSERVED" ? "id" : "en"}>{alert.subject}</p>
              <p className="mt-1 break-words text-secondary-foreground" lang={alert.kind === "BROKER_SIGNAL_OBSERVED" ? "id" : "en"}>{alert.detail}</p>
              <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-secondary-foreground">{wib(alert.context?.occurred_utc ?? alert.created_utc)} WIB · {label(alert.delivery)}
                  {alert.mobile_state ? ` · Ponsel: ${label(alert.mobile_state)}` : ""}{alert.last_error ? ` · ${alert.last_error}` : ""}</p>
                <button type="button" className={`min-h-11 cursor-pointer rounded-md border-0 bg-transparent px-2 text-xs text-foreground underline disabled:opacity-45 ${focusRing}`} disabled={busy}
                  aria-label={`${alert.read_utc ? "Tandai belum dibaca" : "Tandai dibaca"}: ${label(alert.kind)}`}
                  onClick={() => act("alerts-read", { ids: [alert.id], read: !alert.read_utc })}>
                  {alert.read_utc ? "Tandai belum dibaca" : "Tandai dibaca"}</button>
              </div>
            </li>
          ))}
          {rows.length === 0 && <li className="text-secondary-foreground">{alerts.recent.length === 0
            ? "Belum ada peringatan. Aktifkan jenis peringatan yang ingin dicatat."
            : "Tidak ada peringatan yang cocok dengan filter."}</li>}
        </ul>
        {rows.length > shown && <button type="button" className={`${secondary} mt-3`} onClick={() => setShown(shown + PAGE)}>
          Tampilkan lebih banyak</button>}
        <p className="mt-3 text-xs text-secondary-foreground">Hingga 100 peringatan terakhir; disimpan 30 hari.</p>
      </Panel>
      {ask === "test" && <Confirm title="Kirim satu pesan uji?" action="Kirim pesan uji" onCancel={() => setAsk(null)}
        onConfirm={() => { setAsk(null); act("alerts-mobile-test", {}, "Pesan uji diantrekan. Hasil menunggu jawaban terminal."); }}>
        <p>Satu pesan tanpa data akun atau order akan diserahkan ke terminal yang terikat. Izin ini hanya untuk satu pesan.</p></Confirm>}
      {ask === "revoke" && <Confirm title="Hapus MetaQuotes ID?" action="Hapus" onCancel={() => setAsk(null)}
        onConfirm={() => { setAsk(null); onMobile(false); }}>
        <p>Pesan yang masih ditahan dibatalkan dan bukti penerimaan tidak berlaku lagi. Pesan yang sudah diserahkan ke terminal tidak dapat ditarik; hasilnya tetap dicatat. Riwayat peringatan di aplikasi tetap ada.</p></Confirm>}
    </div>
  );
}
