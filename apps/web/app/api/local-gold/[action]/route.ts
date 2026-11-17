import { timingSafeEqual } from "node:crypto";
import { NextResponse } from "next/server";
import { BffError, callEngine, localEngineOnly } from "../../../../lib/server/engineFetch";

export const dynamic = "force-dynamic";

// One flat action name per upstream route. A flat name keeps the single
// dynamic segment, and the table is the allow-list: an action that is not
// named here never reaches the engine.
const ROUTES: Record<string, { path: string; method: "GET" | "POST"; body?: boolean }> = {
  status: { path: "", method: "GET" },
  check: { path: "/check", method: "POST" },
  start: { path: "/start", method: "POST" },
  stop: { path: "/stop", method: "POST" },
  consent: { path: "/consent", method: "POST", body: true },
  exec: { path: "/exec", method: "GET" },
  "exec-connect": { path: "/exec/connect", method: "POST", body: true },
  "exec-disconnect": { path: "/exec/disconnect", method: "POST" },
  "exec-settings": { path: "/exec/settings", method: "POST", body: true },
  "exec-submit": { path: "/exec/submit", method: "POST" },
  "exec-step": { path: "/exec/step", method: "POST", body: true },
  "exec-kill": { path: "/exec/kill", method: "POST", body: true },
  "exec-reset": { path: "/exec/reset", method: "POST" },
  "exec-auto": { path: "/exec/auto", method: "POST" },
};

const MAX_BODY = 4096;
// Each monitored timeframe is its own engine journal, selected by the engine's
// own `?timeframe=` query. M15 is the bare route. Execution routes take no
// timeframe: the engine's automatic pass covers M15 and H1 itself.
const TIMEFRAMES = ["M15", "H1"] as const;

const reply = (body: unknown, status: number) => NextResponse.json(body, {
  status, headers: { "Cache-Control": "no-store" },
});

async function handle(request: Request, action: string, method: "GET" | "POST") {
  const route = ROUTES[action];
  if (process.env.VSIGNAL_PLATFORM_ENABLED === "true" || process.env.VSIGNAL_LOCAL_GOLD_ENABLED !== "true" || !route) {
    return reply({ error: "unavailable" }, 404);
  }
  const host = request.headers.get("host") ?? new URL(request.url).host;
  if (!/^(localhost|127\.0\.0\.1)(:\d{1,5})?$/.test(host)) return reply({ error: "local only" }, 403);
  if (method === "POST" && request.headers.get("origin") !== `http://${host}`) {
    return reply({ error: "invalid origin" }, 403);
  }
  if (!localEngineOnly()) {
    return reply({ error: "local engine required" }, 503);
  }
  const expected = process.env.VSIGNAL_LOCAL_GOLD_OWNER_TOKEN ?? "";
  const presented = request.headers.get("x-local-owner-token") ?? "";
  const a = Buffer.from(expected);
  const b = Buffer.from(presented);
  if (a.length < 32 || a.length !== b.length || !timingSafeEqual(a, b)) {
    return reply({ error: "authorization required" }, 401);
  }
  if (route.method !== method) return reply({ error: "wrong method" }, 405);
  const requested = new URL(request.url).searchParams.get("timeframe") ?? "M15";
  if (!(TIMEFRAMES as readonly string[]).includes(requested)
    || (action.startsWith("exec") && requested !== "M15")) {
    return reply({ error: "invalid timeframe" }, 400);
  }
  const query = requested === "M15" ? "" : `?timeframe=${requested}`;
  let body: string | undefined;
  if (route.body) {
    const raw = await request.text();
    // The engine validates every field with `extra="forbid"`; this stage only
    // refuses what should never be forwarded at all.
    if (raw.length > MAX_BODY) return reply({ error: "oversized request" }, 413);
    try {
      const data = JSON.parse(raw);
      if (typeof data !== "object" || data === null || Array.isArray(data)) {
        return reply({ error: "invalid request" }, 400);
      }
      body = JSON.stringify(data);
    } catch {
      return reply({ error: "invalid request" }, 400);
    }
  }
  try {
    const upstream = await callEngine(`/api/local/gold${route.path}${query}`, {
      method,
      headers: { Authorization: `Bearer ${expected}`, ...(body ? { "Content-Type": "application/json" } : {}) },
      body,
      timeoutMs: action === "check" ? 45_000 : 10_000,
    });
    if (upstream.httpStatus === 409 && action === "start") {
      return reply({ error: "fresh verified comparison required before Start" }, 409);
    }
    if (upstream.httpStatus === 409 || upstream.httpStatus === 503) {
      const detail = (upstream.json as { detail?: unknown } | null)?.detail;
      return reply({ error: typeof detail === "string" ? detail.slice(0, 300) : "local engine unavailable" },
        upstream.httpStatus);
    }
    if (upstream.httpStatus === 422) return reply({ error: "invalid settings" }, 422);
    if (upstream.httpStatus !== 200) return reply({ error: "local engine unavailable" }, 503);
    const data = upstream.json as Record<string, unknown>;
    if (!data) return reply({ error: "invalid local engine response" }, 502);
    if (action.startsWith("exec")) {
      // An execution view must carry its own connection and authorization
      // state, or the page would have nothing honest to render.
      if (typeof data.connection !== "object" || typeof data.settings !== "object") {
        return reply({ error: "invalid local engine response" }, 502);
      }
      return reply(data, 200);
    }
    // BROKER_VERIFIED is the broker-first verdict: the engine decided from the
    // monitored terminal's own candles with no external provider. It is a
    // monitoring verdict only -- the view still carries trade_eligible false
    // and a suppressed alert -- but it must reach the browser, or the page
    // would reject every broker-only decision as an invalid response.
    if (!["VERIFIED", "BROKER_VERIFIED", "MISMATCH", "STALE", "UNAVAILABLE"]
      .includes(String(data.verification))) {
      return reply({ error: "invalid local engine response" }, 502);
    }
    // Exactly the timeframe requested. Another timeframe, a malformed value or
    // none at all (an engine from before H1) could be M15's journal shown as H1.
    if (data.timeframe !== requested) {
      return reply({ error: "invalid local engine response" }, 502);
    }
    return reply(process.env.VSIGNAL_LOCAL_GOLD_DEMO === "true" ? { ...data, simulated: true } : data, 200);
  } catch (error) {
    return reply({ error: error instanceof BffError ? error.message : "local engine unavailable" }, 503);
  }
}

export async function GET(request: Request, context: { params: Promise<{ action: string }> }) {
  return handle(request, (await context.params).action, "GET");
}

export async function POST(request: Request, context: { params: Promise<{ action: string }> }) {
  return handle(request, (await context.params).action, "POST");
}
