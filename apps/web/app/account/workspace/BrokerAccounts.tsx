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
type Step = NonNullable<Dashboard["journey"]>[number];
const STATE = { OK: ["good", "Terpenuhi"], TODO: ["warn", "Belum"], WARN: ["bad", "Periksa"], UNKNOWN: ["flat", "Belum diketahui"] } as const;
const APP = "Buka VSignal di folder Applications Anda, lalu pilih Mulai pemantauan baca saja.";
const FAULT: [RegExp, string][] = [
  [/binding|identity|login/i, "Terminal yang terbuka bukan akun yang terdaftar. Masuk ke akun Demo yang benar di terminal terisolasi."],
  [/tick_at|stale|future/i, "Harga broker tidak bergerak: pasar tutup atau koneksi terputus. Data akan pulih sendiri setelah tersambung."],
  [/No such file|unsafe|missing|FileNotFound/i, "EA belum mengirim data. Pasang VSigDemoBridge pada grafik emas di terminal terisolasi."],
  [/422|403/, "Data terminal ditolak: akun, simbol, atau izinnya tidak cocok dengan sesi ini."],
];
const STEP: Record<string, (item: Step) => { title: string; todo: string }> = {
  HOST_ENROLLED: () => ({ title: "Mac terhubung ke akun ini", todo: `${APP} Mac ini akan dihubungkan ke akun yang sedang ditampilkan.` }),
  APPROVAL: (item) => ({ title: "Izin sesi berlaku", todo: item.reason === "EXPIRED"
    ? `Izin berakhir${item.until ? ` ${wib(item.until)} WIB` : ""}. ${APP}` : APP }),
  HOST_REPORTING: () => ({ title: "Host melapor", todo: "Sesi sudah ada tetapi agen belum melapor. Tunggu satu menit; bila tetap, akhiri lalu mulai lagi sesinya." }),
  TERMINAL: (item) => ({ title: "Data terminal segar", todo: FAULT.find(([test]) => test.test(item.fault ?? ""))?.[1]
    ?? "Buka terminal terisolasi untuk akun ini, pastikan tersambung dan VSigDemoBridge terpasang." }),
  EA_BUILD: (item) => ({ title: "EA terminal melapor", todo: item.order_code
    ? "EA trader terpasang: dapat mengirim order Demo, hanya dalam sesi yang Anda izinkan di VSignal.app."
    : "Isi EA belum dilaporkan; terlihat setelah terminal mengirim data dari versi terbaru." }),
  BROKER_CONNECTED: () => ({ title: "MT5 baca saja dihubungkan", todo: "Di Auto Trading, pilih Hubungkan MT5 (baca saja)." }),
  MONITORING: () => ({ title: "Pemantauan M15/H1 dinyalakan", todo: "Di Monitoring, tekan Mulai pemantauan otomatis." }),
};
const LABEL = /^[A-Za-z0-9][A-Za-z0-9 ._-]{1,39}$/;
const MARGIN = ["Netting", "Exchange", "Hedging"];

export function BrokerAccounts({ dashboard, busy, act }: { dashboard: Dashboard; busy: boolean; act: Act }) {
  const [name, setName] = useState("");
  const [rename, setRename] = useState("");
  const accounts = dashboard.broker_accounts;
  const active = accounts?.find((item) => item.active);
  if (!accounts || !active) return null;
  const blockers = dashboard.switch_blockers ?? [];
  const terminal = active.terminal;
  const valid = LABEL.test(name);
  const journey = (dashboard.journey ?? []).map((item) => ({ ...item, ...STEP[item.code]?.(item) }));
  const next = journey.find((item) => item.state === "TODO");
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
      {journey.length > 0 && <div className="mt-4" role="group" aria-label="Kesiapan pemantauan">
        <p className="mb-2 text-sm font-semibold">{next ? `Langkah berikutnya: ${next.title}` : "Semua langkah pemantauan terpenuhi."}</p>
        {next?.todo && <p className="mb-3 text-sm text-secondary-foreground">{next.todo}</p>}
        <ul className="m-0 grid list-none gap-x-4 gap-y-1 p-0 text-sm sm:grid-cols-2">
          {journey.map((item) => <li key={item.code} className="flex items-start justify-between gap-2 border-b border-border py-1.5">
            <span className="min-w-0">{item.title ?? item.code}
              {item.state !== "OK" && item !== next && item.todo && <span className="block text-xs text-secondary-foreground">{item.todo}</span>}</span>
            <Badge kind={STATE[item.state][0]}>{STATE[item.state][1]}</Badge></li>)}
        </ul>
        {dashboard.observation_only && <p className="mt-3 text-xs text-secondary-foreground">
          Akun ini baru untuk pengamatan. Order Demo tersedia setelah Anda memberi izin Demo untuk akun ini di VSignal.app.</p>}
      </div>}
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
        <Disclosure title="Ganti nama akun" summary={accountName(active)}>
          <Field label="Nama baru"><input value={rename} maxLength={40} className={input} onChange={(event) => setRename(event.target.value)} /></Field>
          <button type="button" className={`${secondary} mt-3`} disabled={busy || !LABEL.test(rename)}
            onClick={() => { act("accounts-rename", { account_id: active.id, label: rename.trim() }, "Nama akun diganti."); setRename(""); }}>
            Simpan nama</button>
          <p className="mt-3 text-xs text-secondary-foreground">Putuskan atau hapus akun dari VSignal.app, Broker & Akun.</p>
        </Disclosure>
        <Disclosure title="Tambah akun broker" summary="mulai kosong dan nonaktif">
          <p className="mb-3 text-sm text-secondary-foreground">Cara termudah: VSignal.app, Broker & Akun, Tambah akun broker. Di sana terminal MT5 terpisah disiapkan dan setiap langkah dipandu. Akun yang ditambahkan di sini dapat dilanjutkan di sana dengan nama yang sama.</p>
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
