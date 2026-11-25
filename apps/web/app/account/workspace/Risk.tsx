"use client";

import { Check, Gauge, Minus, ShieldCheck } from "lucide-react";
import { Badge } from "../../gold/ui";
import { TIMEFRAMES, type Dashboard } from "../types";
import { BOUND_LABEL, badge, gate, label, text, wib } from "./labels";
import { Disclosure, Figure, Panel } from "./parts";
import { DYNAMIC_SHORT, lotText } from "./settings";
import type { ExecSettings } from "../types";

type Execution = Dashboard["execution"];

export const executionState = (execution: Execution): string =>
  execution.status?.state ?? (execution.settings.mode === "DISABLED" ? "OFF"
    : execution.kill_switch ? "BLOCKED" : "READY");

/** Which rules the engine's limit figures were computed under. It applies the owner policy in MT5 Demo only. */
export function limitBasis(execution: Execution): { name: string; detail: string; demo: boolean } {
  const { settings: { mode }, owner_policy: policy } = execution;
  const ceilings = policy ? ` Batas pemilik di MT5 Demo terpisah: rugi harian $${policy.max_daily_loss}, ${policy.max_concurrent} posisi, ${policy.max_exposure_lots} lot.` : "";
  if (mode === "MT5_DEMO") return policy
    ? { name: "Batas efektif MT5 Demo", demo: true,
      detail: `Yang lebih ketat dari pengaturan Anda dan kebijakan pemilik${policy.current ? "" : " (kebijakan sedang tidak berlaku; entri ditolak)"}.` }
    : { name: "Pengaturan MT5 Demo", demo: false, detail: "Kebijakan pemilik tidak tersedia; ini bukan izin atau kapasitas Demo." };
  return mode === "SIMULATED"
    ? { name: "Kapasitas simulasi", demo: false, detail: `Hanya dari pengaturan Anda; kebijakan pemilik tidak diterapkan pada angka ini.${ceilings}` }
    : { name: "Pratinjau pengaturan", demo: false, detail: `Mode nonaktif. Hanya dari pengaturan Anda; kebijakan pemilik tidak diterapkan pada angka ini.${ceilings}` };
}

export function RiskToday({ execution }: { execution: Execution }) {
  const limits = execution.limits;
  // Loss budget, positions and exposure are account-wide: both timeframes report the same figure.
  const row = limits?.available ? limits.timeframes.M15 ?? limits.timeframes.H1 : undefined;
  const basis = limitBasis(execution);
  const left = row?.daily_risk_remaining;
  const known = row && left != null;
  const share = known && Number(row.daily_loss_limit) > 0
    ? Math.min(1, Math.max(0, 1 - Number(left) / Number(row.daily_loss_limit))) : 0;
  return (
    <Panel title="Status Risiko Hari Ini" icon={<Gauge size={18} />}
      aside={!row ? <Badge>Belum tersedia</Badge> : !known ? <Badge kind="warn">Tidak diketahui</Badge>
        : Number(left) <= 0 ? <Badge kind="bad">Batas tercapai</Badge> : <Badge kind="good">Dalam batas</Badge>}>
      {!row && <p className="text-sm text-secondary-foreground">
        {text(limits?.detail) || "Batas efektif belum tersedia. Hubungkan akun untuk menghitungnya."}
      </p>}
      {row && <>
        <p className="mb-3 text-xs text-secondary-foreground"><strong className={basis.demo ? "text-primary" : "text-foreground"}>{basis.name}.</strong> {basis.detail}</p>
        {known && <div role="progressbar" aria-label="Anggaran risiko harian terpakai" aria-valuemin={0}
          aria-valuemax={100} aria-valuenow={Math.round(share * 100)}
          className="h-2.5 overflow-hidden rounded-full bg-secondary">
          <div className={`h-full rounded-full ${share >= 1 ? "bg-negative" : share >= 0.75 ? "bg-warning" : "bg-positive"}`}
            style={{ width: `${Math.max(share * 100, 1.5)}%` }} />
        </div>}
        <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Figure label="Risiko terpakai" value={`$${row.daily_risk_used}`} note={`dari $${row.daily_loss_limit}`} />
          <Figure label="Sisa risiko" value={known ? `$${left}` : "tidak diketahui"} />
          <Figure label="Sisa posisi" value={row.positions_remaining} />
          <Figure label="Sisa eksposur" value={`${row.exposure_lots_remaining} lot`} />
        </dl>
        {(row.owner_policy_binds ?? []).length > 0 && <p className="mt-2 text-xs text-secondary-foreground">
          Dibatasi kebijakan pemilik: {row.owner_policy_binds!.map((key) => BOUND_LABEL[key] ?? key).join(", ")}
        </p>}
      </>}
    </Panel>
  );
}

export function OwnerPolicy({ execution }: { execution: Execution }) {
  const policy = execution.owner_policy;
  const until = execution.session?.policy?.valid_until_utc;
  return (
    <section aria-label="Kebijakan pemilik" className="min-w-0 rounded-xl border border-primary/30 bg-primary/5 p-4 sm:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <ShieldCheck size={18} aria-hidden="true" className="text-primary" />Kebijakan Pemilik
          <span className="text-sm font-normal text-secondary-foreground">(MT5 Demo)</span>
        </h2>
        {policy && <Badge kind={policy.current ? "good" : "bad"}>{policy.current ? "Berlaku" : "Tidak berlaku"}</Badge>}
      </div>
      {!policy && <p className="text-sm text-secondary-foreground">
        Belum ada kebijakan pemilik terpasang. MT5 Demo tetap terkunci; batas di formulir berlaku untuk simulasi.
      </p>}
      {policy && <>
        <dl className="grid grid-cols-3 gap-3">
          {[["Batas rugi / order", `$${policy.max_cash_loss_per_order}`], ["Batas rugi / hari", `$${policy.max_daily_loss}`],
            ["Maks. lot / order", policy.max_lot]].map(([name, value]) => (
            <div key={name} className="min-w-0 border-l border-border pl-3 first:border-l-0 first:pl-0">
              <dt className="text-xs text-secondary-foreground">{name}</dt>
              <dd className="mt-1 break-words text-xl font-semibold tabular-nums sm:text-2xl">{value}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-xs text-secondary-foreground">
          {execution.settings.mode === "MT5_DEMO" ? "Selalu menang atas pengaturan Anda." : "Tidak diterapkan pada simulasi; selalu menang di MT5 Demo."}{" "}
          Maks. {policy.max_trades_per_day} entri/hari · {policy.max_concurrent} posisi · {policy.max_exposure_lots} lot total
          {until ? ` · s.d. ${wib(until)} WIB` : ""}
        </p>
      </>}
    </section>
  );
}

/** Four separate facts. Being configured or armed never stands in for being authorized. */
export function StateChain({ execution, wide }: { execution: Execution; wide?: boolean }) {
  const { settings, session, status, authorization } = execution;
  const demo = settings.mode === "MT5_DEMO";
  const allowed = demo && authorization?.current === true && (session?.state === "READY" || session?.state === "ARMED");
  const running = executionState(execution) === "RUNNING";
  const steps: [string, boolean, string][] = [
    ["Terkonfigurasi", settings.mode !== "DISABLED", settings.mode === "DISABLED" ? "Mode nonaktif" : `Mode ${label(settings.mode)}`],
    ["Terotorisasi", allowed, demo ? allowed ? "Sesi Demo pemilik berlaku" : "Belum ada sesi Demo yang berlaku"
      : settings.mode === "SIMULATED" ? "Tidak diperlukan untuk simulasi" : "Tidak ada izin eksekusi"],
    ["Aktif (armed)", settings.auto_execute && status?.armed !== false, settings.auto_execute ? "Entri otomatis dinyalakan" : "Entri otomatis belum dinyalakan"],
    ["Berjalan", running, running ? demo ? "Menunggu sinyal; host dan EA belum terverifikasi" : "Menunggu sinyal baru" : "Tidak memproses entri"],
  ];
  return (
    <ol aria-label="Tahap eksekusi" className={`m-0 grid list-none grid-cols-2 gap-2 p-0 ${wide ? "xl:grid-cols-4" : ""}`}>
      {steps.map(([name, on, detail]) => (
        <li key={name} className={`flex items-start gap-2 rounded-lg border p-2.5 sm:p-3 ${on ? "border-positive/40 bg-positive-muted" : "border-border bg-background"}`}>
          <span aria-hidden="true" className={`mt-0.5 grid size-5 shrink-0 place-items-center rounded-full ${on ? "bg-positive text-background" : "bg-secondary text-secondary-foreground"}`}>
            {on ? <Check size={13} strokeWidth={3} /> : <Minus size={13} strokeWidth={3} />}
          </span>
          <span className="min-w-0 text-sm"><span className="font-semibold">{name}</span><span className="sr-only">{on ? ": ya" : ": belum"}</span>
            <span className="block text-xs text-secondary-foreground">{detail}</span></span>
        </li>
      ))}
    </ol>
  );
}

const exitText = (eff: Pick<ExecSettings, "exit_mode" | "sl_distance" | "tp_distance">) =>
  eff.exit_mode === "DYNAMIC" ? DYNAMIC_SHORT : eff.exit_mode === "NONE" ? "Tanpa SL/TP" : `SL ${eff.sl_distance} / TP ${eff.tp_distance}`;

export function LimitsPanel({ execution }: { execution: Execution }) {
  const limits = execution.limits;
  const blocked = limits?.available ? TIMEFRAMES.map((frame) => {
    const count = limits.timeframes[frame]?.blocks.length ?? 0;
    return `${frame}: ${count ? `${count} alasan blokir` : "tidak ada blokir"}`;
  }).join(" · ") : "Belum tersedia";
  return (
    <Disclosure title="Batas efektif & alasan blokir" icon={<ShieldCheck size={18} />} summary={blocked}>
      <section aria-label="Batas risiko efektif" className="text-sm">
        {!limits?.available && <p className="text-secondary-foreground">{text(limits?.detail) || "Belum tersedia."}</p>}
        {limits?.available && <>
          <p className="text-secondary-foreground">
            <strong className="text-foreground">{limitBasis(execution).name}.</strong> {limitBasis(execution).detail} Nilai tersimpan yang dipakai mesin sekarang. Profil {label(limits.profile)} · ekuitas awal hari ${limits.day_open_equity} ·
            realisasi untuk batas risiko ${limits.realized_today} (semua kelas pada akun ini, bukan kinerja).
          </p>
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            {TIMEFRAMES.map((frame) => {
              const row = limits.timeframes[frame];
              if (!row) return null;
              return (
                <div key={frame} role="group" aria-label={`Batas ${frame}`} className="min-w-0 rounded-lg border border-border bg-background p-4">
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">{frame}
                    {!row.enabled && <Badge>Entri otomatis mati</Badge>}</h3>
                  <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    <Figure label="Sisa risiko harian" value={row.daily_risk_remaining === null ? "tidak diketahui" : `$${row.daily_risk_remaining} dari $${row.daily_loss_limit}`} />
                    <Figure label="Target laba harian" value={`$${row.daily_profit_target}`} />
                    <Figure label="Keluar" value={exitText(row.effective)} />
                    <Figure label="Ukuran" value={lotText(row.effective as ExecSettings)} />
                    <Figure label="Arah" value={label(row.effective.direction)} />
                    <Figure label="Spread maks." value={row.max_spread ?? row.effective.max_spread} />
                    <Figure label="Sisa entri" value={row.trades_remaining}
                      note={row.timeframe_trades_cap !== null ? `batas ${frame}: ${row.timeframe_trades_cap}` : undefined} />
                    <Figure label="Sisa posisi" value={row.positions_remaining} />
                    <Figure label="Sisa eksposur" value={`${row.exposure_lots_remaining} lot`} />
                    <Figure label="Lot Buy" value={row.sides.BUY.lot ?? "diblokir"} />
                    <Figure label="Lot Sell" value={row.sides.SELL.lot ?? "diblokir"} />
                  </dl>
                  {(row.owner_policy_binds ?? []).length > 0 && <p className="mt-3 text-xs text-secondary-foreground">
                    Dibatasi kebijakan pemilik: {row.owner_policy_binds!.map((key) => BOUND_LABEL[key] ?? key).join(", ")}
                  </p>}
                  {row.blocks.length > 0 && <div className="mt-3 rounded-md border border-warning/40 bg-warning/10 p-3">
                    <p className="text-xs font-semibold text-amber-200">Entri diblokir oleh:</p>
                    <ul className="mt-1 list-disc space-y-1 pl-5">
                      {row.blocks.map((block) => <li key={block.gate}>{gate(block.gate)}
                        <span lang="en" className="block text-xs text-secondary-foreground">{block.detail}</span></li>)}
                    </ul>
                  </div>}
                </div>
              );
            })}
          </div>
        </>}
      </section>
    </Disclosure>
  );
}

export function ExecutionBadge({ execution }: { execution: Execution }) {
  const state = executionState(execution);
  return <Badge kind={execution.kill_switch && state !== "OFF" ? "bad" : badge(state)}>Eksekusi: {label(state)}</Badge>;
}
