import { timingSafeEqual } from "node:crypto";
import { NextResponse } from "next/server";
import { BffError, callEngine, localEngineOnly } from "../../../../lib/server/engineFetch";

export const dynamic = "force-dynamic";

const actions = new Set(["status", "check", "start", "stop", "consent"]);
const reply = (body: unknown, status: number) => NextResponse.json(body, {
  status, headers: { "Cache-Control": "no-store" },
});

async function handle(request: Request, action: string, method: "GET" | "POST") {
  if (process.env.VSIGNAL_LOCAL_GOLD_ENABLED !== "true" || !actions.has(action)) {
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
  if ((action === "status") !== (method === "GET")) return reply({ error: "wrong method" }, 405);
  let body: string | undefined;
  if (action === "consent") {
    try {
      const data = await request.json();
      if (typeof data !== "object" || data === null || Object.keys(data).length !== 1 || typeof data.enabled !== "boolean") {
        return reply({ error: "invalid consent" }, 400);
      }
      body = JSON.stringify(data);
    } catch {
      return reply({ error: "invalid consent" }, 400);
    }
  }
  try {
    const upstream = await callEngine(`/api/local/gold${action === "status" ? "" : `/${action}`}`, {
      method,
      headers: { Authorization: `Bearer ${expected}`, ...(body ? { "Content-Type": "application/json" } : {}) },
      body,
      timeoutMs: action === "check" ? 45_000 : 10_000,
    });
    if (upstream.httpStatus === 409 && action === "start") {
      return reply({ error: "fresh verified comparison required before Start" }, 409);
    }
    if (upstream.httpStatus !== 200) return reply({ error: "local engine unavailable" }, 503);
    const data = upstream.json as Record<string, unknown>;
    if (!data || !["VERIFIED", "MISMATCH", "STALE", "UNAVAILABLE"].includes(String(data.verification))) {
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
