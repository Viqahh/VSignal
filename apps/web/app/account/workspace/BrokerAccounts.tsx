"use client";

import { useState } from "react";
import { Landmark } from "lucide-react";
import { Badge } from "../../gold/ui";
import type { BrokerAccount, Dashboard } from "../types";
import type { Act } from "./AutoTrading";
import { wib } from "./labels";
import { Disclosure, Field, Figure, input, Note, secondary, Select } from "./parts";

export const accountName = (item: BrokerAccount) =>
  item.label || (item.terminal ? `${item.terminal.server} ${item.terminal.login_masked}` : "Akun pertama");

const CONNECTION = {
  LIVE: ["good", "Terhubung"], STALE: ["warn", "Data terakhir, tidak terhubung"], NEVER: ["flat", "Belum pernah terhubung"],
} as const;
const BLOCKER: Record<string, string> = {
  EXECUTION_NOT_OFF: "Matikan eksekusi dan aktifkan penghentian darurat.",
  UNRESOLVED_ORDER: "Ada order yang belum selesai direkonsiliasi.",
  OPEN_POSITION: "Ada posisi atau order tertunda pada akun broker ini.",
  UNRESOLVED_COMMAND: "Ada perintah yang belum dijawab terminal.",
  MONITORING_ON: "Hentikan pemantauan M15 dan H1.",
  SESSION_OPEN: "Akhiri sesi dari VSignal.app.",
};
const SPEC: Record<string, string> = {
  digits: "Digit harga", tick_size: "Ukuran tick", tick_value: "Nilai tick (mata uang akun)", contract_size: "Ukuran kontrak",
  volume_min: "Lot minimum", volume_max: "Lot maksimum", volume_step: "Kelipatan lot", stop_level_points: "Jarak stop (poin)",
  freeze_level_points: "Freeze level (poin)", margin_per_lot: "Margin per lot", margin_currency: "Mata uang margin",
  profit_currency: "Mata uang profit", commission_per_lot: "Komisi per lot", swap_mode: "Mode swap", swap_long: "Swap beli",
  swap_short: "Swap jual", filling_flags: "Mode pengisian", execution_mode: "Mode eksekusi", sessions: "Jam perdagangan",
};
const CASH: Record<string, string> = {
  "account currency is not verified for risk": "Mata uang akun belum terverifikasi untuk perhitungan risiko.",
  "account currency differs from the symbol's profit currency": "Mata uang akun berbeda dari mata uang profit simbol.",
  "broker tick value does not match the contract size": "Nilai tick broker tidak cocok dengan ukuran kontrak.",
};
const MARGIN = ["Netting", "Exchange", "Hedging"];

export function BrokerAccounts({ dashboard, busy, act }: { dashboard: Dashboard; busy: boolean; act: Act }) {
  const [name, setName] = useState("");
  const accounts = dashboard.broker_accounts;
  const active = accounts?.find((item) => item.active);
  if (!accounts || !active) return null;
  const blockers = dashboard.switch_blockers ?? [];
  const terminal = active.terminal;
  const live = dashboard.agents.some((agent) => agent.state === "LIVE");
  const valid = /^[A-Za-z0-9][A-Za-z0-9 ._-]{1,39}$/.test(name);
  // What is missing, in the order the owner can act on it.
  const steps = [
    ...(dashboard.agents.some((agent) => agent.state !== "REVOKED") ? [] : ["Daftarkan host untuk akun ini di Akun & Host."]),
    ...(live ? [] : ["Pilih terminal broker yang sama di VSignal.app, lalu mulai sesi pemantauan baca saja."]),
    ...(active.connection === "LIVE" ? [] : ["Terminal belum mengirim data segar: masuk ke akun Demo di terminal terisolasi dan pasang EA baca saja."]),
    ...(dashboard.execution.connection.kind === "MT5_LOCAL" ? [] : ["Hubungkan MT5 (baca saja) di Auto Trading."]),
  ];
  return (
    <section aria-label="Akun broker" className="mb-4 min-w-0 rounded-xl border border-border bg-card p-4 sm:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <span aria-hidden="true" className="flex text-primary"><Landmark size={18} /></span>Akun broker</h2>
        <Badge kind={CONNECTION[active.connection][0]}>{CONNECTION[active.connection][1]}</Badge>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <div className="min-w-0">
          <Select label="Akun yang ditampilkan" value={active.id}
            options={accounts.map((item) => ({ value: item.id, label: accountName(item), disabled: item.id !== active.id && (busy || blockers.length > 0) }))}
            onChange={(id) => { if (id !== active.id && !busy) act("accounts-activate", { account_id: id }, "Akun broker diganti. Pengaturan dan riwayat tiap akun terpisah."); }} />
          {accounts.length > 1 && blockers.length > 0 && <div className="mt-2"><Note tone="warn">
            Akun belum dapat diganti: {blockers.map((code) => BLOCKER[code] ?? code).join(" ")}</Note></div>}
        </div>
        <dl className="grid min-w-0 grid-cols-2 gap-4 sm:grid-cols-4">
          <Figure label="Server" value={terminal?.server ?? "—"} note={terminal?.login_masked} />
          <Figure label={terminal?.cent ? "Saldo broker (sen)" : "Saldo broker"} value={terminal ? `${terminal.balance} ${terminal.currency}` : "—"}
            note={terminal?.cent ? "Akun sen: 100 sen = 1 unit" : "Saldo asli dari terminal, bukan simulasi"} />
          <Figure label="Simbol emas" value={terminal?.symbol ?? "—"} note={terminal?.bid ? `${terminal.bid} / ${terminal.ask}` : undefined} />
          <Figure label="Leverage" value={terminal?.leverage ? `1:${terminal.leverage}` : "—"}
            note={terminal?.margin_mode != null ? MARGIN[terminal.margin_mode] : undefined} />
        </dl>
      </div>
      {active.connection !== "LIVE" && terminal?.read_at_utc && <p className="mt-3 text-xs text-secondary-foreground">
        Angka di atas terakhir dibaca {wib(terminal.read_at_utc)} WIB; bukan kondisi saat ini.</p>}
      {active.cash_note && <div className="mt-3"><Note tone="warn">{CASH[active.cash_note] ?? active.cash_note} Perhitungan lot dan entri ditolak.</Note></div>}
      {steps.length > 0 && <ol className="mb-0 mt-3 list-decimal space-y-1 pl-5 text-sm text-secondary-foreground" aria-label="Langkah kesiapan">
        {steps.map((step) => <li key={step}>{step}</li>)}</ol>}
      <div className="mt-4 grid gap-3">
        {terminal && <Disclosure title="Spesifikasi dari broker"
          summary={active.unavailable.length ? `${active.unavailable.length} belum tersedia` : "lengkap"}>
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {Object.entries(active.specification).map(([key, value]) => <Figure key={key} label={SPEC[key] ?? key}
              value={key === "sessions" ? `${String(value).split(";").length - 1} sesi per minggu` : String(value)} />)}
          </dl>
          {active.unavailable.length > 0 && <p className="mt-3 text-sm text-secondary-foreground">
            Belum tersedia: {active.unavailable.map((key) => SPEC[key] ?? key).join(", ")}. Tindakan yang memerlukannya ditolak.</p>}
        </Disclosure>}
        <Disclosure title="Tambah akun broker" summary="mulai kosong dan nonaktif">
          <Field label="Nama akun" hint={<p className="text-xs text-secondary-foreground">Huruf, angka, spasi, titik, atau strip. Izin, pengaturan, dan riwayat akun lain tidak disalin.</p>}>
            <input value={name} maxLength={40} className={input} onChange={(event) => setName(event.target.value)} />
          </Field>
          <button type="button" className={`${secondary} mt-3`} disabled={busy || !valid}
            onClick={() => { act("accounts-add", { label: name.trim() }, "Akun broker ditambahkan. Pilih akun itu untuk menyiapkannya."); setName(""); }}>
            Tambah akun</button>
        </Disclosure>
      </div>
    </section>
  );
}
