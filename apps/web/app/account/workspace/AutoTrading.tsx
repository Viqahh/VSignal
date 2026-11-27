"use client";

import { useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Clock, Pause, Play, Plug, RotateCcw, Save, Scale, ShieldCheck, SlidersHorizontal, Square, TestTube } from "lucide-react";
import { Badge } from "../../gold/ui";
import {
  TIMEFRAMES, type Dashboard, type ExecSettings, type LotPreviewAnswer, type Timeframe, type TimeframeSettings,
} from "../types";
import { badge, label, text, wib } from "./labels";
import { Orders } from "./Orders";
import {
  Confirm, danger, Disclosure, Field, Figure, gold, input, Note, Panel, secondary, Segmented, Select, Tabs,
} from "./parts";
import { executionState, LimitsPanel, OwnerPolicy, RiskToday, StateChain } from "./Risk";
import {
  BARE_WARNING, BOUNDS, changed, DYNAMIC_NOTE, DYNAMIC_SHORT, effective, EMPTY_FRAME, FRAME_NUMBERS, frameKey, lotText, PRESETS, profileOf, rebase, riskReward, validate,
  type FrameNumberKey, type NumberKey, type Profile,
} from "./settings";

export type Act = (action: string, body?: unknown, message?: string) => void;
export type Post = <T>(action: string, body?: unknown) => Promise<T>;

const DIRECTIONS = [{ value: "BUY_ONLY", label: "Buy" }, { value: "SELL_ONLY", label: "Sell" }, { value: "BOTH", label: "Keduanya" }] as const;
const EXITS = [{ value: "MANUAL", label: "Manual" }, { value: "DYNAMIC", label: "Dinamis (ATR)" },
  { value: "NONE", label: "Tanpa SL/TP" }] as const;
const PROFILES: { id: Profile; icon: typeof Scale; note: string }[] = [
  { id: "CONSERVATIVE", icon: ShieldCheck, note: "Risiko lebih ketat" },
  { id: "BALANCED", icon: Scale, note: "Risiko moderat" },
  { id: "CUSTOM", icon: SlidersHorizontal, note: "Atur sendiri" },
];
const profileSummary = (id: Profile) => id === "CUSTOM" ? "Semua nilai di bawah dipakai"
  : `${PRESETS[id].risk_per_trade_pct}% per entri · maks. ${PRESETS[id].max_trades_per_day} entri · ${PRESETS[id].max_concurrent} posisi`;

const HIDDEN_FIELD_HOME: Record<string, "daily" | "advanced"> = {
  daily_profit_target_pct: "daily", daily_loss_limit_pct: "daily", daily_profit_target_usd: "daily",
  daily_loss_limit_usd: "daily", max_trades_per_day: "daily", max_concurrent: "daily", max_reentry_after_sl: "daily",
  session_start: "advanced", session_end: "advanced", max_spread: "advanced", max_exposure_lots: "advanced",
};

export function AutoTrading({ dashboard, busy, act, post, children }: {
  dashboard: Dashboard; busy: boolean; act: Act; post: Post; children?: React.ReactNode;
}) {
  const execution = dashboard.execution;
  const settings = execution.settings;
  const formId = useId();
  const [saved, setSaved] = useState(settings);
  const [draft, setDraft] = useState(settings);
  const [scope, setScope] = useState<"general" | Timeframe>("general");
  const [confirming, setConfirming] = useState(false);
  // Derived from props during render, React's pattern for this. The page polls: an identical
  // answer is a new object, and edits in progress must outlive it.
  if (saved !== settings) {
    setSaved(settings);
    if (changed(saved, settings)) setDraft(rebase(saved, draft, settings));
  }
  const set = <K extends keyof ExecSettings>(key: K, value: ExecSettings[K]) =>
    setDraft((current) => ({ ...current, [key]: value }));

  const form = useRef<HTMLFormElement>(null);
  // Invalid fields the current mode or profile hides, opened for correction on request.
  const [fixing, setFixing] = useState<string[]>([]);
  const at = (path: string) => {
    const [frame, key] = path.includes(".") ? path.split(".") as ["m15" | "h1", FrameNumberKey] : [null, path as keyof ExecSettings];
    return frame ? { frame, key: key as FrameNumberKey, value: draft[frame]?.[key as FrameNumberKey] }
      : { frame: null, key: key as keyof ExecSettings, value: draft[key as keyof ExecSettings] };
  };
  const edit = (path: string, raw: string) => {
    const field = at(path);
    const whole = (BOUNDS as Record<string, { whole?: boolean }>)[field.key]?.whole;
    const value = whole ? raw === "" ? NaN : Number(raw) : raw;
    setDraft((current) => field.frame
      ? { ...current, ...(field.key === "tp_distance" ? { rr_ratio: null } : {}),
          [field.frame]: { ...(current[field.frame] ?? EMPTY_FRAME), [field.key]: value } }
      : { ...current, ...(field.key === "tp_distance" ? { rr_ratio: null } : {}), [field.key]: value });
  };
  /** Take the owner to one field, changing no setting: its own control if shown, else a correction box. */
  const reveal = (path: string) => {
    const find = () => form.current?.querySelector<HTMLElement>(`[data-field="${path}"]`);
    const frame = TIMEFRAMES.find((item) => path.startsWith(`${frameKey(item)}.`));
    if (!find()) flushSync(() => setScope(frame ?? "general"));
    if (!find()) flushSync(() => setFixing((list) => [...list, path]));
    const field = find();
    const section = field?.closest("details");
    if (section) section.open = true;
    field?.focus();
    field?.scrollIntoView?.({ block: "center" });
  };
  const errors = validate(draft);
  const invalid = Object.keys(errors).length > 0;
  const dirty = changed(settings, draft);
  const profile = profileOf(draft);
  const preset = profile !== "CUSTOM";
  const demoReady = execution.live_send.state === "READY";
  const policy = execution.owner_policy;
  const state = executionState(execution);
  const sessionState = execution.session?.state;

  const policyWarn = (value: unknown, limit: string | number | undefined, unit = "") =>
    limit !== undefined && Number(value) > Number(limit)
      ? `Kebijakan pemilik ${unit}${limit} tetap berlaku di MT5 Demo.` : undefined;
  const number = (key: NumberKey, name: string, step: string, extra: { hint?: string; warn?: string; tone?: string } = {}) => (
    <Field label={name} error={errors[key]} warn={extra.warn}
      hint={extra.hint && <p className={`text-xs ${extra.hint.startsWith("Risk :") ? "font-semibold text-primary" : "text-secondary-foreground"}`}>{extra.hint}</p>}>
      <input type="number" inputMode="decimal" data-field={key} aria-label={name} step={step} className={`${input} ${extra.tone ?? ""}`} aria-invalid={Boolean(errors[key])}
        value={typeof draft[key] === "number" && Number.isNaN(draft[key]) ? "" : String(draft[key] ?? "")}
        onChange={(event) => setDraft((current) => ({ ...current,
          ...(key === "tp_distance" ? { rr_ratio: null } : {}), [key]: (typeof settings[key] === "number"
          ? event.target.value === "" ? NaN : Number(event.target.value)
          : event.target.value) as ExecSettings[NumberKey] }))} />
    </Field>
  );
  const capHint = preset ? "Profil memakai nilai yang lebih ketat." : undefined;
  const eff = effective(draft, "M15");
  const usd = draft.daily_limit_unit === "USD";
  const daily = (kind: "loss_limit" | "profit_target") => usd ? `$${eff[`daily_${kind}_usd`]}` : `${eff[`daily_${kind}_pct`]}%`;
  const hidden = (home: string) => Object.keys(errors).some((key) => HIDDEN_FIELD_HOME[key] === home);

  const startBlock = execution.kill_switch ? "Untuk akun Demo, mulai dari Victory AI app. Untuk simulasi, lepas penghentian darurat dahulu."
    : settings.mode === "DISABLED" ? "Pilih mode eksekusi lalu simpan."
      : settings.auto_execute ? "Entri otomatis sudah aktif."
        : dirty ? "Simpan atau reset perubahan dahulu; Mulai hanya memakai pengaturan tersimpan."
          : settings.mode === "MT5_DEMO" && sessionState !== undefined && sessionState !== "READY"
            ? "Mulai sesi Demo dari Victory AI app; konfirmasi di sana juga menyalakan entri otomatis."
            : state === "BLOCKED" ? text(execution.status?.reason) || "Eksekusi diblokir." : "";
  // Settings are configuration: they save with execution off and the emergency stop on.
  const saveBlock = invalid ? Object.values(errors)[0] : "";
  const toSave = execution.kill_switch ? { ...draft, mode: "DISABLED" as const, auto_execute: false } : draft;

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="grid min-w-0 gap-4 lg:grid-cols-2">
        <OwnerPolicy execution={execution} />
        <RiskToday execution={execution} />
      </div>

      <Panel title="Status eksekusi" aside={<Badge kind={badge(state)}>{label(state)}</Badge>}>
        <p className="mb-3 text-sm text-secondary-foreground" aria-label="Rincian status eksekusi">
          <strong className="text-foreground">{label(state)}</strong> · mode {label(settings.mode)}
          {execution.kill_switch ? " · penghentian darurat aktif" : ""}
          {execution.status ? ` — ${text(execution.status.reason)}` : ""}
        </p>
        <StateChain execution={execution} wide />
        {execution.status?.send && <p className="mt-3 text-xs text-amber-200" aria-label="Kesiapan kirim">
          {execution.status.send.path === "SIMULATED"
            ? "Simulasi: tidak ada order yang dikirim ke broker."
            : `Kesiapan kirim Demo: engine ${execution.status.send.engine_verified ? "terverifikasi" : "belum terverifikasi"}; host dan EA belum terverifikasi dari sini. ${execution.status.armed ? "Aktif (armed) bukan bukti order dapat terkirim." : ""}`}
        </p>}
        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-border pt-4">
          <p className="min-w-0 flex-1 basis-60 text-sm text-secondary-foreground">
            <strong className="text-foreground">Penghentian darurat {execution.kill_switch ? "aktif" : "siaga"}.</strong>{" "}
            {execution.kill_switch
              ? "Tidak ada entri baru; posisi terbuka tidak ditutup."
              : "Tombolnya selalu terlihat di bilah atas; menolak semua entri baru tanpa menutup posisi."}
          </p>
          {execution.kill_switch && <p className="w-full text-xs text-secondary-foreground">
            Pengaturan tetap dapat disimpan. Untuk Auto Trading Demo tidak perlu dilepas di sini: Mulai sesi Demo di Victory AI app mengaturnya setelah Anda menyetujui.</p>}
          {execution.kill_switch && !dashboard.switch_blockers?.includes("SESSION_OPEN") && <button type="button" className={secondary} disabled={busy}
            onClick={() => act("exec-kill", { engaged: false },
              "Penghentian darurat dilepas. Eksekusi tetap nonaktif sampai Anda mengaktifkannya.")}>
            Lepas untuk simulasi
          </button>}
        </div>
      </Panel>

      <Connection dashboard={dashboard} busy={busy} act={act} />

      <form ref={form} id={formId} noValidate className="flex min-w-0 flex-col gap-4" onSubmit={(event) => {
        event.preventDefault();
        if (!invalid) setFixing([]);
        if (!invalid) act("exec-settings", toSave, "Pengaturan eksekusi disimpan.");
      }}>
        <div className="grid min-w-0 gap-4 xl:grid-cols-[3fr_2fr]">
          <Panel title="1. Pilih profil">
            <fieldset aria-label="Profil strategi" className="grid gap-3 sm:grid-cols-3">
              {PROFILES.map(({ id, icon: Icon, note }) => (
                <label key={id} className={`relative flex min-w-0 cursor-pointer gap-3 rounded-lg border p-3.5 has-focus-visible:ring-2 has-focus-visible:ring-ring ${
                  profile === id ? "gm-gold-selected" : "border-border bg-background hover:border-secondary-foreground"}`}>
                  <input type="radio" name={`${formId}-profile`} aria-label={label(id)} className="absolute inset-0 m-0 cursor-pointer opacity-0"
                    checked={profile === id} onChange={() => set("strategy_profile", id)} />
                  <Icon size={22} aria-hidden="true" className="mt-0.5 shrink-0 text-primary" />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold">{label(id)}</span>
                    <span className="block text-xs text-secondary-foreground">{note}</span>
                    <span className="mt-1.5 block text-xs text-secondary-foreground">{profileSummary(id)}</span>
                  </span>
                  <span aria-hidden="true" className={`mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border ${profile === id ? "border-primary" : "border-secondary-foreground"}`}>
                    {profile === id && <span className="size-2 rounded-full bg-primary" />}</span>
                </label>
              ))}
            </fieldset>
            <fieldset aria-label="Risk : Reward" className="mt-4 border-t border-border pt-4">
              <legend className="text-sm font-semibold">Risk : Reward</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {(["1", "2"] as const).map((ratio) => <button key={ratio} type="button"
                  data-field="rr_ratio" aria-pressed={draft.rr_ratio === ratio}
                  className={`${secondary} ${draft.rr_ratio === ratio ? "gm-gold-selected" : ""}`}
                  onClick={() => set("rr_ratio", ratio)}>1:{ratio}</button>)}
                {profile === "CUSTOM" && draft.rr_ratio && <button type="button" className={secondary}
                  onClick={() => set("rr_ratio", null)}>TP manual</button>}
              </div>
              <p className="mt-2 text-xs text-secondary-foreground">
                {draft.rr_ratio ? "Pada aturan Manual, TP dihitung dari SL efektif M15/H1. Mengubah TP manual menghapus pilihan RR; aturan Dinamis tetap memakai ATR."
                  : "Belum memilih RR baru: TP tersimpan tetap dipakai, termasuk rasio lama 1:1,5."}
              </p>
              {errors.rr_ratio && <p className="mt-1 text-xs text-red-300">{errors.rr_ratio}</p>}
              <EffectiveSummary draft={draft} />
            </fieldset>
            <p className="mt-3 text-xs text-secondary-foreground" aria-label="Keterangan profil">
              {preset
                ? `${label(profile)} membatasi risiko; BELUM TERVALIDASI untuk keuntungan. Nilai Custom Anda tetap tersimpan.`
                : "Profil adalah pengaturan risiko, bukan strategi tervalidasi atau jaminan profit. Pada Custom, nilai M15/H1 mengganti nilai umum."}
            </p>
          </Panel>
          <Panel title="2. Mode & timeframe aktif">
            <div className="flex flex-col gap-4">
              <Segmented label="Eksekusi" value={draft.mode} onChange={(value) => set("mode", value)}
                options={[{ value: "DISABLED", label: "Nonaktif" }, { value: "SIMULATED", label: "Simulasi" },
                  ...(draft.mode === "MT5_DEMO" || demoReady ? [{ value: "MT5_DEMO" as const, label: "MT5 Demo" }] : [])]}
                note="Auto Trading Demo dinyalakan dari Victory AI app (Mulai sesi Demo); mode di sini mengikuti sendiri." />
              <a className={`${secondary} no-underline`} href="vsignal://auto-trading">Buka Victory AI app</a>
              <fieldset aria-label="Timeframe aktif" className="grid grid-cols-2 gap-3">
                {TIMEFRAMES.map((frame) => {
                  const on = draft.auto_timeframes.includes(frame);
                  return (
                    <label key={frame} className={`flex min-h-14 cursor-pointer items-center gap-3 rounded-lg border px-3 ${on ? "gm-gold-selected" : "border-border bg-background"}`}>
                      <input type="checkbox" data-field={frame === "M15" ? "auto_timeframes" : undefined} aria-label={frame} className="size-5 shrink-0 accent-primary" checked={on}
                        onChange={(event) => set("auto_timeframes", event.target.checked
                          ? TIMEFRAMES.filter((item) => item === frame || draft.auto_timeframes.includes(item))
                          : draft.auto_timeframes.filter((item) => item !== frame))} />
                      <span className="min-w-0 text-sm"><span className="font-semibold">{frame}</span>
                        <span className="block text-xs text-secondary-foreground">{on ? "Aktif" : "Tidak aktif"}</span></span>
                    </label>
                  );
                })}
              </fieldset>
              {errors.auto_timeframes && <p className="text-xs text-red-300">{errors.auto_timeframes}</p>}
            </div>
          </Panel>
        </div>

        {fixing.length > 0 && <Panel title="Perbaiki nilai tersembunyi"
          aside={<button type="button" className={`${secondary} !px-3`} disabled={fixing.some((path) => errors[path])}
            onClick={() => setFixing([])}>Tutup</button>}>
          <p className="mb-4 text-sm text-secondary-foreground">
            Tidak dipakai pada mode atau profil yang dipilih, tetapi ikut tersimpan. Hanya nilai ini yang berubah.
          </p>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {fixing.map((path) => {
              const field = at(path);
              const frame = field.frame ? `${field.frame.toUpperCase()} ` : "";
              const name = field.key === "session_start" ? "Mulai sesi" : field.key === "session_end" ? "Akhir sesi"
                : `${frame}${BOUNDS[field.key as NumberKey].label}`;
              return <Field key={path} label={name} error={errors[path]}>
                <input type={String(field.key).startsWith("session_") ? "time" : "number"} step="any" data-field={path} aria-label={`${name} (tersembunyi)`}
                  className={input} aria-invalid={Boolean(errors[path])}
                  value={Number.isNaN(field.value) ? "" : String(field.value ?? "")}
                  onChange={(event) => edit(path, event.target.value)} />
              </Field>;
            })}
          </div>
        </Panel>}

        <Panel title="3. Pengaturan trading">
          <Tabs label="Cakupan pengaturan" prefix="scope" value={scope} onChange={setScope} className="max-w-md"
            items={[{ id: "general", label: "Umum" }, ...TIMEFRAMES.map((frame) => ({
              id: frame, label: frame, mark: !preset && draft[frameKey(frame)] ? "•" : undefined }))]} />
          <div role="tabpanel" id={`scope-panel-${scope}`} aria-labelledby={`scope-tab-${scope}`} className="mt-4">
            {scope === "general" ? <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <Segmented label="Arah yang diizinkan" value={draft.direction} options={[...DIRECTIONS]}
                  onChange={(value) => set("direction", value)} />
                {!preset && <>
                  <Select label="Ukuran lot" value={draft.lot_mode} onChange={(value) => set("lot_mode", value)}
                    options={[{ value: "MANUAL", label: "Manual" }, { value: "AUTO_COMPOUND", label: "Auto Compound" },
                      { value: "RISK_PCT", label: "Berbasis risiko (%)" }]} />
                  {draft.lot_mode === "MANUAL" && number("manual_lot", "Lot manual", "0.01",
                    { warn: policyWarn(draft.manual_lot, policy?.max_lot) })}
                  {draft.lot_mode === "AUTO_COMPOUND" && <>
                    <Derived label="Lot per order" value={draft.starting_capital ? "modal / 100.000" : "saldo / 100.000"}
                      note="Dibulatkan turun ke langkah volume broker." />
                    <Field label="Modal awal (USD)" error={errors.starting_capital}
                      hint={<p className="text-xs text-secondary-foreground">Kosong: saldo broker. Diisi: modal ini ditambah hasil Victory AI sejak disimpan, tidak pernah di atas saldo broker.</p>}>
                      <input type="number" inputMode="decimal" data-field="starting_capital" aria-label="Modal awal (USD)" step="1" min="0" className={input}
                        aria-invalid={Boolean(errors.starting_capital)} value={draft.starting_capital ?? ""}
                        onChange={(event) => set("starting_capital", event.target.value === "" ? null : event.target.value)} />
                    </Field></>}
                  <Select label="Aturan keluar" value={draft.exit_mode} options={[...EXITS]}
                    onChange={(value) => set("exit_mode", value)} />
                </>}
                {(preset || draft.lot_mode === "RISK_PCT") && number("risk_per_trade_pct", "Risiko per entri %", "0.05",
                  { hint: preset ? `${capHint} Efektif ${eff.risk_per_trade_pct}%.` : "Dari ekuitas awal hari, termasuk komisi; dibulatkan turun." })}
                {!preset && draft.exit_mode === "MANUAL" && <>
                  {number("tp_distance", "Jarak take profit", "0.1", { tone: "!border-positive" })}
                  {number("sl_distance", "Jarak stop loss", "0.1", {
                    tone: "!border-negative",
                    hint: riskReward(draft.sl_distance, draft.tp_distance)
                      ? `Risk : Reward — ${riskReward(draft.sl_distance, draft.tp_distance)}` : undefined })}
                </>}
                {!preset && draft.exit_mode === "NONE" && <Derived label="SL / TP" value="Tidak ada" note={policy && !policy.allow_unprotected
                  ? "Izin Demo akun ini belum mengizinkan entri tanpa SL/TP." : undefined} />}
                {!preset && draft.exit_mode === "DYNAMIC" && <Derived label="SL / TP" value={DYNAMIC_SHORT} note={DYNAMIC_NOTE} />}
              </div>
              {!preset && TIMEFRAMES.some((frame) => effective(draft, frame).exit_mode === "NONE")
                && <div className="mt-4" role="alert"><Note tone="warn">{BARE_WARNING}</Note></div>}
              {!preset && draft.lot_mode === "AUTO_COMPOUND" && <LotPreview disabled={busy} post={post} />}
            </> : <FrameFields key={scope} frame={scope} draft={draft} errors={errors}
              onChange={(value, manualTp) => setDraft((current) => ({ ...current,
                ...(manualTp ? { rr_ratio: null } : {}), [frameKey(scope)]: value }))} />}
          </div>
        </Panel>

        <Disclosure title="4. Manajemen risiko harian" icon={<ShieldCheck size={18} />} problem={hidden("daily")}
          summary={`Rugi maks. ${daily("loss_limit")} · target ${daily("profit_target")} · ${eff.max_trades_per_day} entri · ${eff.max_concurrent} posisi · entri ulang ${label(eff.reentry_mode).toLowerCase()}`}>
          <div className="flex flex-col gap-4">
            <Segmented label="Satuan batas harian" value={draft.daily_limit_unit ?? "PCT"} onChange={(value) => set("daily_limit_unit", value)}
              options={[{ value: "USD", label: "USD" }, { value: "PCT", label: "Persentase" }]} />
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {usd ? <>
                {number("daily_profit_target_usd", "Target laba harian USD", "1")}
                {number("daily_loss_limit_usd", "Batas rugi harian USD", "1", { warn: policyWarn(draft.daily_loss_limit_usd, policy?.max_daily_loss, "$") })}
              </> : <>
                {number("daily_profit_target_pct", "Target laba harian %", "0.1", { hint: preset ? `Efektif ${eff.daily_profit_target_pct}%.` : undefined })}
                {number("daily_loss_limit_pct", "Batas rugi harian %", "0.1", { hint: preset ? `Efektif ${eff.daily_loss_limit_pct}%.` : undefined })}
              </>}
              {number("max_trades_per_day", "Batas entri per hari", "1", { hint: preset ? `Efektif ${eff.max_trades_per_day}.` : undefined, warn: policyWarn(eff.max_trades_per_day, policy?.max_trades_per_day) })}
              {number("max_concurrent", "Batas posisi bersamaan", "1", { hint: preset ? `Efektif ${eff.max_concurrent}.` : undefined, warn: policyWarn(eff.max_concurrent, policy?.max_concurrent) })}
              {preset ? <Derived label="Entri ulang setelah stop" value={label(eff.reentry_mode)} note={`Ditetapkan profil ${label(profile)}.`} />
                : <Select label="Entri ulang" value={draft.reentry_mode ?? "LIMITED"} onChange={(value) => set("reentry_mode", value)}
                  options={[{ value: "OFF", label: "Mati" }, { value: "LIMITED", label: "Terbatas" }, { value: "RISK_LIMITED", label: "Dibatasi risiko" }]} />}
              {!preset && (draft.reentry_mode ?? "LIMITED") === "LIMITED" && number("max_reentry_after_sl", "Jumlah entri ulang", "1")}
            </div>
            <p className="text-xs text-secondary-foreground">
              {preset && capHint ? `${capHint} ` : ""}
              {eff.reentry_mode === "RISK_LIMITED" ? "Dibatasi risiko: maks. 3 stop, lot tidak lebih besar, dan rugi ditambah risiko baru paling banyak separuh batas rugi harian terketat. " : ""}
              {policy ? `Kebijakan pemilik selalu menang di MT5 Demo: rugi harian $${policy.max_daily_loss}, rugi per order $${policy.max_cash_loss_per_order}, ${policy.max_trades_per_day} entri, ${policy.max_concurrent} posisi.` : "Tidak ada kebijakan pemilik terpasang."}
            </p>
          </div>
        </Disclosure>

        <Disclosure title="5. Pengaturan lanjutan" icon={<SlidersHorizontal size={18} />} problem={hidden("advanced")}
          summary={`${draft.session_mode === "CUSTOM" ? `${draft.session_start}–${draft.session_end} WIB` : "Jam broker"} · spread ${draft.max_spread} · eksposur ${draft.max_exposure_lots} lot · tutup 24 jam ${draft.close_after_24h ? "aktif" : "mati"}`}>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Select label="Sesi perdagangan" value={draft.session_mode} onChange={(value) => set("session_mode", value)}
              options={[{ value: "BROKER_HOURS", label: "Jam broker" }, { value: "CUSTOM", label: "Jendela waktu sendiri" }]} />
            {draft.session_mode === "CUSTOM" && (["session_start", "session_end"] as const).map((key) => (
              <Field key={key} label={key === "session_start" ? "Mulai sesi (WIB)" : "Akhir sesi (WIB)"} error={errors[key]}>
                <input type="time" data-field={key} aria-label={key === "session_start" ? "Mulai sesi" : "Akhir sesi"} value={draft[key]}
                  className={input} aria-invalid={Boolean(errors[key])} onChange={(event) => set(key, event.target.value)} />
              </Field>
            ))}
            {number("max_spread", "Batas spread", "0.01")}
            {number("max_exposure_lots", "Batas eksposur (lot)", "0.01", { warn: policyWarn(draft.max_exposure_lots, policy?.max_exposure_lots) })}
          </div>
          <label className="mt-4 flex min-h-11 cursor-pointer items-center gap-3 text-sm">
            <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={draft.close_after_24h}
              onChange={(event) => set("close_after_24h", event.target.checked)} />
            <span>Tutup otomatis setelah 24 jam tanpa TP/SL</span>
          </label>
          <p className="mt-1 flex items-center gap-2 text-xs text-secondary-foreground">
            <Clock size={14} aria-hidden="true" className="shrink-0" />Jeda setelah TP: {draft.cooldown_minutes_after_tp} menit (tetap). Batas spread dan entri khusus M15/H1 ada di tab M15/H1.
          </p>
          {execution.session_notice && draft.session_mode === "BROKER_HOURS" && <p className="mt-2 text-xs text-secondary-foreground">{text(execution.session_notice)}</p>}
        </Disclosure>
      </form>

      <LimitsPanel execution={execution} />
      <Orders execution={execution} />
      {children}

      <div role="group" aria-label="Kontrol eksekusi otomatis"
        className="sticky bottom-0 z-10 -mx-4 border-t border-border bg-background/95 px-4 py-3 backdrop-blur-sm lg:mx-0 lg:rounded-t-xl lg:border-x">
        <p role="status" aria-label="Status formulir" className={`mb-2 text-xs ${invalid ? "text-red-300" : dirty ? "text-warning" : "text-secondary-foreground"}`}>
          {invalid ? `${Object.keys(errors).length} nilai perlu diperbaiki — ${Object.values(errors)[0]}`
            : dirty ? `Perubahan belum disimpan.${execution.kill_switch ? " Dapat disimpan sekarang; eksekusi tetap mati." : ""}`
              : settings.auto_execute ? `Entri otomatis: ${label(state)}. Semua perubahan tersimpan.`
                : `Semua perubahan tersimpan.${startBlock ? ` Mulai belum tersedia: ${startBlock}` : ""}`}
        </p>
        {invalid && <button type="button" className={`${secondary} mb-2 !px-3 max-sm:w-full`}
          onClick={() => reveal(Object.keys(errors)[0])}>Tampilkan &amp; perbaiki</button>}
        <div className="grid grid-cols-6 gap-2 sm:flex sm:flex-wrap">
          <button type="button" className={`${secondary} col-span-3 !px-3 ${dirty ? "" : "max-sm:hidden"}`} disabled={busy || !dirty} onClick={() => { setDraft(settings); setFixing([]); }}
            title="Kembalikan formulir ke pengaturan tersimpan"><RotateCcw size={16} aria-hidden="true" />Reset</button>
          <button type="submit" form={formId} className={`${secondary} col-span-3 !px-3 ${dirty ? "" : "max-sm:hidden"}`} aria-label="Simpan pengaturan eksekusi"
            disabled={busy || !dirty || Boolean(saveBlock)} title={saveBlock || undefined}><Save size={16} aria-hidden="true" />Simpan</button>
          <button type="button" className={`${gold} col-span-2 !px-2 sm:ml-auto sm:!px-5`} disabled={busy || Boolean(startBlock)}
            title={startBlock || undefined} onClick={() => setConfirming(true)}><Play size={16} aria-hidden="true" />Mulai</button>
          <button type="button" className={`${secondary} col-span-2 !px-2 sm:!px-4`} disabled={busy || !settings.auto_execute}
            onClick={() => act("exec-control", { action: "PAUSE" }, "Entri baru dijeda; posisi tetap dipantau.")}>
            <Pause size={16} aria-hidden="true" />Jeda</button>
          <button type="button" className={`${danger} col-span-2 !px-2 sm:!px-4`} disabled={busy || settings.mode === "DISABLED"}
            onClick={() => act("exec-control", { action: "STOP" }, "Entri otomatis dihentikan.")}>
            <Square size={16} aria-hidden="true" />Hentikan</button>
        </div>
      </div>

      {confirming && <Confirm title={`Mulai entri otomatis ${label(settings.mode)}?`} action="Ya, mulai"
        onCancel={() => setConfirming(false)} onConfirm={() => {
          setConfirming(false);
          // Conditions can change while the dialog is open; the engine checks again either way.
          if (!startBlock) act("exec-control", { action: "START" }, "Entri otomatis aktif.");
        }}>
        <dl className="grid grid-cols-2 gap-3">
          <Figure label="Profil" value={label(profileOf(settings))} />
          <Figure label="Timeframe" value={settings.auto_timeframes.join(", ")} />
          {settings.auto_timeframes.map((frame) => {
            const e = effective(settings, frame);
            return <Figure key={frame} label={`${frame} efektif`} value={frameText(e)} />;
          })}
          <Figure label="Maks. posisi" value={effective(settings, "M15").max_concurrent} />
        </dl>
        {settings.mode === "MT5_DEMO" && <p className="mt-4 rounded-md border border-warning/40 bg-warning/10 p-3 text-amber-100">
          Ini dapat mengirim order ke akun Demo di dalam sesi pemilik yang sudah berlaku. Tombol ini tidak membuat atau memperpanjang izin.
        </p>}
        <p className="mt-4 text-secondary-foreground">
          Setiap entri tetap memerlukan sinyal BUY/SELL baru dan semua batas risiko. Hasil tidak dijamin.
        </p>
      </Confirm>}
    </div>
  );
}

const frameText = (e: ExecSettings) =>
  `${e.exit_mode === "DYNAMIC" ? DYNAMIC_SHORT : e.exit_mode === "NONE" ? "TANPA SL/TP" : `TP ${e.tp_distance} | SL ${e.sl_distance}`} | ${lotText(e)} | ${label(e.direction)}`;

function Derived({ label: name, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="min-w-0 text-sm">
      <p className="mb-1.5 text-secondary-foreground">{name}</p>
      <p className="flex min-h-11 items-center rounded-md border border-dashed border-border px-3 font-semibold">{value}</p>
      {note && <p className="mt-1.5 text-xs text-secondary-foreground">{note}</p>}
    </div>
  );
}

function EffectiveSummary({ draft }: { draft: ExecSettings }) {
  return (
    <div className="mt-3 rounded-lg border border-border bg-background p-3">
      <p className="mb-3 text-sm font-semibold">Nilai efektif M15 / H1</p>
      <div className="grid gap-4 sm:grid-cols-2">
        {TIMEFRAMES.map((frame) => {
          const e = effective(draft, frame);
          return <dl key={frame} aria-label={`Efektif profil ${frame}`} className="grid grid-cols-3 gap-3">
            <Figure label={`${frame} SL / TP`} value={e.exit_mode === "MANUAL" ? `${e.sl_distance} / ${e.tp_distance}` : e.exit_mode === "DYNAMIC" ? DYNAMIC_SHORT : "Tidak ada"} />
            <Figure label="Risk : Reward" value={e.exit_mode === "MANUAL" ? riskReward(e.sl_distance, e.tp_distance) ?? "—" : "—"} />
            <Figure label="Ukuran" value={lotText(e)} />
          </dl>;
        })}
      </div>
    </div>
  );
}

function FrameFields({ frame, draft, errors, onChange }: {
  frame: Timeframe; draft: ExecSettings; errors: Record<string, string>; onChange: (value: TimeframeSettings | null, manualTp?: boolean) => void;
}) {
  const own = draft[frameKey(frame)] ?? EMPTY_FRAME;
  const [open, setOpen] = useState(draft[frameKey(frame)] !== null);
  const [stash, setStash] = useState<TimeframeSettings | null>(null);
  const preset = profileOf(draft) !== "CUSTOM";
  const custom = open || (draft[frameKey(frame)] ?? null) !== null;
  const put = (change: Partial<TimeframeSettings>) => {
    const next = { ...own, ...change };
    setOpen(true);
    onChange(Object.values(next).every((item) => item === null) ? null : next,
      Object.hasOwn(change, "tp_distance"));
  };
  const e = effective(draft, frame);
  const summary = <p aria-label={`Efektif ${frame}`} className="rounded-md bg-muted px-3 py-2 text-xs text-secondary-foreground">
    Efektif: <span className="font-semibold text-foreground">{frameText(e)}</span>
    {` | spread ${e.max_spread} | ${!preset && own.max_trades_per_day !== null ? `maks. ${own.max_trades_per_day} entri ${frame}, ` : ""}maks. ${e.max_trades_per_day} entri total`}
  </p>;
  if (preset) return <div className="flex flex-col gap-3">
    {summary}
    <p className="text-sm text-secondary-foreground">
      Parameter {frame} ditetapkan profil {label(profileOf(draft))}.
      {draft[frameKey(frame)] ? ` Nilai Custom ${frame} Anda tetap tersimpan.` : ""}
    </p>
  </div>;
  const shown = FRAME_NUMBERS.filter(({ key }) =>
    (key !== "sl_distance" && key !== "tp_distance") || e.exit_mode === "MANUAL")
    .filter(({ key }) => key !== "manual_lot" || draft.lot_mode === "MANUAL");
  // An override nobody can see would be a surprise, so a hidden one is always counted here.
  const kept = FRAME_NUMBERS.filter((item) => !shown.includes(item) && own[item.key] !== null).map((item) => item.label);
  const follow = (key: FrameNumberKey) => String(key === "max_trades_per_day" ? draft.max_trades_per_day : draft[key]);
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm">
          <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={!custom} aria-label={`${frame} gunakan pengaturan umum`}
            onChange={(event) => {
              if (event.target.checked) {
                setStash(draft[frameKey(frame)]);
                setOpen(false);
                onChange(null);
              } else {
                setOpen(true);
                onChange(stash);
              }
            }} />
          <span>Gunakan pengaturan umum</span>
        </label>
        {summary}
      </div>
      {!custom && <p className="text-sm text-secondary-foreground">
        {frame} mengikuti semua nilai Umum. Hapus centang untuk mengganti nilai tertentu.
      </p>}
      {custom && <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <Select label={`${frame} arah`} value={own.direction ?? "UMUM"}
          options={[{ value: "UMUM", label: `Ikuti umum (${label(draft.direction)})` }, ...DIRECTIONS]}
          onChange={(value) => put({ direction: value === "UMUM" ? null : value })} />
        <Select label={`${frame} aturan keluar`} value={own.exit_mode ?? "UMUM"}
          options={[{ value: "UMUM", label: `Ikuti umum (${label(draft.exit_mode)})` }, ...EXITS]}
          onChange={(value) => put({ exit_mode: value === "UMUM" ? null : value })} />
        {shown.map(({ key, label: name, step }) => {
          const inherited = own[key] === null;
          const error = errors[`${frameKey(frame)}.${key}`];
          const value = own[key];
          return (
            <Field key={key} label={`${frame} ${name}`} error={error}
              hint={<label className="flex min-h-8 cursor-pointer items-center gap-2 text-xs text-secondary-foreground">
                <input type="checkbox" className="size-4 shrink-0 accent-primary" checked={inherited} aria-label={`${frame} ${name} ikuti umum`}
                  onChange={(event) => put({ [key]: event.target.checked ? null
                    : key === "max_trades_per_day" ? draft.max_trades_per_day : draft[key] })} />
                {inherited ? `Ikuti umum (${follow(key)}${key === "max_trades_per_day" ? " gabungan" : ""})` : "Ikuti umum"}
              </label>}>
              <input type="number" inputMode="decimal" data-field={`${frameKey(frame)}.${key}`} step={step} aria-label={`${frame} ${name}`} disabled={inherited} className={input}
                aria-invalid={Boolean(error)}
                value={inherited ? follow(key) : typeof value === "number" && Number.isNaN(value) ? "" : String(value)}
                onChange={(event) => put({ [key]: key === "max_trades_per_day"
                  ? event.target.value === "" ? NaN : Number(event.target.value) : event.target.value })} />
            </Field>
          );
        })}
      </div>}
      {custom && <p className="text-xs text-secondary-foreground">
        {e.exit_mode === "MANUAL" && riskReward(e.sl_distance, e.tp_distance) ? `Risk : Reward ${frame} — ${riskReward(e.sl_distance, e.tp_distance)}. ` : ""}
        Batas {frame} tidak pernah melonggarkan batas akun.
        {kept.length > 0 ? ` Tersimpan namun tidak dipakai pada mode ini: ${kept.join(", ")}.` : ""}
      </p>}
    </div>
  );
}

function Connection({ dashboard, busy, act }: { dashboard: Dashboard; busy: boolean; act: Act }) {
  const execution = dashboard.execution;
  const session = execution.session;
  const ready = (value: string) => value === "UNKNOWN" ? "belum diketahui" : label(value).toLowerCase();
  return (
    <Disclosure title="Koneksi & otorisasi Demo" icon={<Plug size={18} />}
      summary={`${execution.connection.kind ? label(execution.connection.kind) : "Belum terhubung"} · sesi Demo ${label(session?.state ?? "OFF").toLowerCase()} · persetujuan ${execution.authorization?.current ? "berlaku" : "tidak ada"}`}>
      <div className="flex flex-col gap-3 text-sm">
        <div className="flex flex-wrap gap-2">
          <button type="button" className={secondary} disabled={busy || execution.connection.kind === "SIMULATED"}
            onClick={() => act("exec-connect", { kind: "SIMULATED" }, "Akun simulasi terhubung.")}>Hubungkan akun simulasi</button>
          {!dashboard.synthetic_deployment && <button type="button" className={secondary} disabled={busy || execution.connection.kind === "MT5_LOCAL"}
            onClick={() => act("exec-connect", { kind: "MT5_LOCAL" }, "Snapshot MT5 Demo tersambung untuk dibaca. Pengiriman order tetap nonaktif.")}>
            Hubungkan MT5 Demo baca saja</button>}
          <button type="button" className={secondary} disabled={busy || !execution.connection.kind}
            onClick={() => act("exec-disconnect", {}, "Koneksi terputus dan otomasi nonaktif.")}>Putuskan</button>
        </div>
        {execution.unavailable_detail && <Note tone="warn">{text(execution.unavailable_detail)}</Note>}
        {session && <Note aria-label="Sesi eksekusi Demo" role="group">
          <p><strong className="text-foreground">Sesi eksekusi Demo: {label(session.state)}</strong>
            {session.session_id
              ? ` · ${session.session_id} · berakhir ${wib(session.valid_until_utc)} WIB · ${session.timeframes.join(", ")} · maks ${session.max_lot} lot, ${session.max_concurrent} posisi`
              : " · tidak ada sesi aktif"}
            {session.policy ? ` · kebijakan ${session.policy.review_id} (${session.policy.account_masked}) s.d. ${wib(session.policy.valid_until_utc)} WIB` : ""}
          </p>
          <p className="mt-1">Kesiapan — engine: {ready(session.readiness.engine)}; host: {ready(session.readiness.host)}; EA: {ready(session.readiness.ea)}. Status tidak diketahui tidak pernah berarti terverifikasi.</p>
          <p className="mt-1">{session.instructions ? text(session.instructions)
            : "Sesi dimulai, dijeda dan diakhiri hanya dari Victory AI app. Tombol Mulai di halaman ini hanya mengaktifkan entri di dalam sesi yang sudah berlaku."}</p>
        </Note>}
        <p className="text-secondary-foreground" aria-label="Persetujuan Demo">
          {execution.authorization
            ? `Persetujuan Demo ${execution.authorization.review_id}: ${execution.authorization.current ? "berlaku" : "tidak berlaku"} s.d. ${wib(execution.authorization.valid_until_utc)} WIB · ${execution.authorization.server} ${execution.authorization.symbol} · maks ${execution.authorization.max_lot} lot`
            : "Belum ada persetujuan operator untuk Demo. Mode MT5 Demo tetap terkunci."}
        </p>
        <p className="text-secondary-foreground"><strong className="text-foreground">Pengiriman Demo: {label(execution.live_send.state)}.</strong> {text(execution.live_send.detail)}</p>
      </div>
    </Disclosure>
  );
}

function LotPreview({ disabled, post }: { disabled: boolean; post: Post }) {
  const [capital, setCapital] = useState("");
  const [answer, setAnswer] = useState<LotPreviewAnswer | null>(null);
  const [problem, setProblem] = useState("");
  const ready = !disabled && /^\d+(\.\d{1,2})?$/.test(capital);
  const preview = async () => {
    setProblem("");
    setAnswer(null);
    try {
      setAnswer(await post<LotPreviewAnswer>("exec-lot-preview", { capital }));
    } catch (failure) {
      setProblem(failure instanceof Error ? failure.message : "Pratinjau lot tidak tersedia.");
    }
  };
  return (
    <div className="mt-4 rounded-lg border border-border bg-background p-4 text-sm" role="group" aria-label="Pratinjau lot">
      <Field label="Pratinjau lot dari modal hipotetis (USD) — tidak disimpan, tidak mengubah ukuran order">
        <span className="flex flex-wrap gap-2">
          <input inputMode="decimal" aria-label="Modal untuk pratinjau lot (USD)" value={capital} className={`${input} max-w-48`}
            // Enter here previews; it must not submit the settings form around it.
            onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); if (ready) void preview(); } }}
            onChange={(event) => setCapital(event.target.value)} />
          <button type="button" className={secondary} disabled={!ready} onClick={() => void preview()}>Pratinjau lot</button>
        </span>
      </Field>
      {answer && <p className={`mt-2 ${answer.blocked ? "text-amber-200" : ""}`}>
        {answer.blocked ? "Hipotetis: di bawah lot minimum broker, entri seperti ini akan ditolak; lot tidak dinaikkan otomatis. " : `Hipotetis: lot ${answer.lot}. `}
        Langkah broker {answer.volume_step}, minimum {answer.volume_min}, maksimum {answer.volume_max}.
        <span lang="en" className="block text-xs text-secondary-foreground">{answer.detail} {answer.note}</span>
      </p>}
      {problem && <p role="alert" className="mt-2 text-amber-200">{problem}</p>}
    </div>
  );
}

export type SmokePreview = {
  account_masked: string; server: string; symbol: string; side: "BUY" | "SELL";
  lot: string; entry_quote: string; sl: string; tp: string; commission: string;
  max_cash_loss: string; notional_exposure_usd: string; max_exposure_lots: string;
  approval_expires_no_later_than_utc: string; positions_total: number;
  pending_orders_total: number; reference_status: string; ready: boolean;
  risk_gates: { name: string; state: string; detail: string }[];
};

export function Smoke({ connected, busy, preview, onPreview }: {
  connected: boolean; busy: boolean; preview: SmokePreview | null; onPreview: () => void;
}) {
  return (
    <Disclosure title="Uji transport Demo — pratinjau saja" icon={<TestTube size={18} />} summary="Tanpa order">
      <div className="text-sm">
        <p className="text-secondary-foreground">
          BUY 0,01 lot dipilih pemilik untuk memeriksa jalur terminal. Ini bukan sinyal AI dan
          tombol ini hanya membaca harga serta gerbang risiko; pengiriman order tetap nonaktif.
        </p>
        <button type="button" className={`${secondary} mt-3`} disabled={busy || !connected} onClick={onPreview}>Lihat pratinjau BUY 0,01 lot</button>
        {!connected && <p className="mt-2 text-xs text-secondary-foreground">Hubungkan MT5 Demo baca saja untuk melihat pratinjau.</p>}
        {preview && <div className="mt-4 rounded-lg border border-border bg-background p-4" role="status">
          <p className="font-semibold">Uji transport Demo · {preview.ready ? "Gerbang lulus" : "Diblokir"}</p>
          <p className="text-xs text-secondary-foreground">Pembanding: {label(preview.reference_status)}. Bukan keputusan AI.</p>
          <dl className="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Figure label="Akun Demo" value={`${preview.server} · ${preview.account_masked}`} />
            <Figure label="Simbol / arah" value={`${preview.symbol} · ${preview.side}`} />
            <Figure label="Lot" value={preview.lot} />
            <Figure label="Harga masuk broker" value={preview.entry_quote} />
            <Figure label="Stop loss / take profit" value={`${preview.sl} / ${preview.tp}`} />
            <Figure label="Komisi minimum (USD)" value={preview.commission} />
            <Figure label="Kerugian terencana maksimum (USD)" value={preview.max_cash_loss} />
            <Figure label="Eksposur nosional (USD)" value={preview.notional_exposure_usd} />
            <Figure label="Batas lot eksposur" value={preview.max_exposure_lots} />
            <Figure label="Posisi / order tertunda" value={`${preview.positions_total} / ${preview.pending_orders_total}`} />
            <Figure label="Batas akhir persetujuan" value={`${wib(preview.approval_expires_no_later_than_utc)} WIB`} />
          </dl>
          <p className="mt-4 font-semibold">Gerbang eksekusi dan risiko</p>
          <ul className="mt-2 list-none space-y-2 p-0">
            {preview.risk_gates.map((item) => <li key={item.name} className="flex flex-wrap items-center gap-2">
              <Badge kind={item.state === "PASS" ? "good" : "bad"}>{item.state === "PASS" ? "Lulus" : label(item.state)}</Badge>
              <span lang="en">{item.name}: {item.detail}</span></li>)}
          </ul>
          <p className="mt-3 text-xs text-amber-200">Pratinjau hilang saat kedaluwarsa. Order memerlukan persetujuan terpisah atas rincian persis ini.</p>
        </div>}
      </div>
    </Disclosure>
  );
}
