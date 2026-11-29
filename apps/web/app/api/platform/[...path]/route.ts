import { NextResponse } from "next/server";
import { BffError, callEngine } from "../../../../lib/server/engineFetch";
import {
  clearedCookie,
  readSession,
  sessionCookie,
} from "../../../../lib/server/platformSession";

export const dynamic = "force-dynamic";

// The allow-list *is* the surface. A path that is not named here never
// reaches the engine, whatever a caller asks for.
//
// The agent routes are deliberately absent: an agent talks to the engine
// directly from the account's own host, with its own device-bound token, and
// never through a browser. There is nothing to proxy for it, and proxying it
// would put an agent credential in a browser's reach.
type Route = {
  path: string;
  method: "GET" | "POST";
  body?: boolean;
  // A route that establishes or ends the browser's session. Its token is
  // moved into an httpOnly cookie and is never returned to the page.
  session?: "open" | "close";
  // A route that may be called without a session cookie.
  anonymous?: boolean;
};

const ROUTES: Record<string, Route> = {
  register: { path: "/auth/register", method: "POST", body: true, session: "open", anonymous: true },
  login: { path: "/auth/login", method: "POST", body: true, session: "open", anonymous: true },
  logout: { path: "/auth/logout", method: "POST", session: "close", anonymous: true },
  "revoke-all": { path: "/auth/revoke-all", method: "POST", session: "close" },
  me: { path: "/me", method: "GET" },
  dashboard: { path: "", method: "GET" },
  monitoring: { path: "/monitoring", method: "POST", body: true },
  "check-now": { path: "/check-now", method: "POST" },
  performance: { path: "/performance", method: "GET" },
  shadow: { path: "/shadow", method: "GET" },
  alerts: { path: "/alerts", method: "GET" },
  "alerts-opt": { path: "/alerts/opt", method: "POST", body: true },
  "alerts-mobile": { path: "/alerts/mobile", method: "POST", body: true },
  "alerts-mobile-test": { path: "/alerts/mobile/test", method: "POST" },
  "alerts-mobile-confirm": { path: "/alerts/mobile/confirm", method: "POST", body: true },
  "alerts-windows-authorize": { path: "/alerts/windows/authorize", method: "POST", body: true },
  "alerts-windows-session": { path: "/alerts/windows/session", method: "POST", body: true },
  "alerts-timeframe": { path: "/alerts/timeframe", method: "POST", body: true },
  "alerts-read": { path: "/alerts/read", method: "POST", body: true },
  "alerts-refresh": { path: "/alerts/refresh", method: "POST" },
  "exec-settings": { path: "/exec/settings", method: "POST", body: true },
  "exec-control": { path: "/exec/control", method: "POST", body: true },
  "exec-lot-preview": { path: "/exec/lot-preview", method: "POST", body: true },
  "exec-connect": { path: "/exec/connect", method: "POST", body: true },
  "exec-disconnect": { path: "/exec/disconnect", method: "POST" },
  "exec-kill": { path: "/exec/kill", method: "POST", body: true },
  "windows-authorize": { path: "/exec/windows/authorize", method: "POST", body: true },
  "windows-session": { path: "/exec/windows/session", method: "POST", body: true },
  "demo-uat-preview": { path: "/exec/demo-uat/preview", method: "GET" },
  "demo-uat-submit": { path: "/exec/demo-uat/submit", method: "POST" },
  "demo-smoke-preview": { path: "/exec/demo-smoke/preview", method: "POST", body: true },
  "demo-smoke-submit": { path: "/exec/demo-smoke/submit", method: "POST" },
  "approval-synthetic": { path: "/approval/synthetic", method: "POST", body: true },
  "accounts-add": { path: "/accounts", method: "POST", body: true },
  "accounts-rename": { path: "/accounts/rename", method: "POST", body: true },
  "accounts-activate": { path: "/accounts/activate", method: "POST", body: true },
  agents: { path: "/agents", method: "GET" },
  "agents-enroll": { path: "/agents/enroll", method: "POST", body: true },
  "agents-revoke": { path: "/agents/revoke", method: "POST", body: true },
};

const MAX_BODY = 8192;
const TIMEOUT_MS = 30_000;

const reply = (body: unknown, status: number, cookie?: string) =>
  NextResponse.json(body, {
    status,
    headers: {
      "Cache-Control": "no-store",
      ...(cookie ? { "Set-Cookie": cookie } : {}),
    },
  });

function secureCookies(request: Request): boolean {
  // Secure everywhere but a plain-http local development origin, where the
  // browser would otherwise discard the cookie and nobody could sign in.
  const url = new URL(request.url);
  if (url.protocol === "https:") return true;
  return !/^(localhost|127\.0\.0\.1)(:\d{1,5})?$/.test(url.host);
}

async function handle(request: Request, segments: string[], method: "GET" | "POST") {
  if (process.env.VSIGNAL_PLATFORM_ENABLED !== "true") {
    return reply({ error: "unavailable" }, 404);
  }
  if (segments.length !== 1) return reply({ error: "unavailable" }, 404);
  const route = ROUTES[segments[0]];
  if (!route || route.method !== method) {
    return reply({ error: route ? "wrong method" : "unavailable" }, route ? 405 : 404);
  }
  const host = request.headers.get("host") ?? new URL(request.url).host;
  if (segments[0] === "shadow" && !/^(localhost|127\.0\.0\.1)(:\d{1,5})?$/.test(host)) {
    return reply({ error: "local only" }, 403);
  }
  if (method === "POST") {
    // Same-origin only. The session cookie is SameSite=Strict as well, so a
    // cross-site form post carries no session *and* is refused here.
    const origin = request.headers.get("origin");
    const expected = new Set([`https://${host}`, `http://${host}`]);
    if (!origin || !expected.has(origin)) return reply({ error: "invalid origin" }, 403);
  }

  const session = readSession(request.headers.get("cookie"));
  if (!session && !route.anonymous) return reply({ error: "sign in required" }, 401);

  let body: string | undefined;
  if (route.body) {
    const raw = await request.text();
    // The engine validates every field with `extra="forbid"`; this stage only
    // refuses what should never be forwarded at all.
    if (raw.length > MAX_BODY) return reply({ error: "oversized request" }, 413);
    try {
      const parsed = JSON.parse(raw);
      if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
        return reply({ error: "invalid request" }, 400);
      }
      body = JSON.stringify(parsed);
    } catch {
      return reply({ error: "invalid request" }, 400);
    }
  }

  // The broker account the page is showing; the engine refuses a write for another.
  const account = request.headers.get("x-vsignal-account");
  if (account !== null && !/^[0-9a-f]{32}$/.test(account)) return reply({ error: "invalid account" }, 400);
  if (segments[0] === "shadow" && !account) return reply({ error: "account required" }, 409);

  try {
    const timeframe = new URL(request.url).searchParams.get("timeframe");
    if (segments[0] === "check-now" && timeframe !== "M15" && timeframe !== "H1") {
      return reply({ error: "invalid timeframe" }, 400);
    }
    const upstream = await callEngine(`/api/platform${route.path}${segments[0] === "check-now" ? `?timeframe=${timeframe}` : ""}`, {
      method,
      headers: {
        ...(session ? { Authorization: `Bearer ${session}` } : {}),
        ...(account ? { "X-VSignal-Account": account } : {}),
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body,
      timeoutMs: TIMEOUT_MS,
    });
    const data = (upstream.json ?? null) as Record<string, unknown> | null;
    if (upstream.httpStatus === 401) {
      if (segments[0] === "login") {
        return reply({ error: "Incorrect email or password." }, 401);
      }
      // The session the cookie carried is gone. Clear it rather than leaving
      // the browser to keep presenting something that will never work again.
      return reply({ error: "sign in required" }, 401, clearedCookie(secureCookies(request)));
    }
    if (upstream.httpStatus !== 200) {
      const detail = data?.detail;
      return reply(
        { error: typeof detail === "string" ? detail.slice(0, 300) : "request refused" },
        [400, 403, 404, 409, 413, 422, 429, 503].includes(upstream.httpStatus)
          ? upstream.httpStatus
          : 502,
      );
    }
    if (!data) return reply({ error: "invalid engine response" }, 502);

    if (route.session === "open") {
      const token = data.session_token;
      if (typeof token !== "string" || token.length < 16) {
        return reply({ error: "invalid engine response" }, 502);
      }
      // The token goes into the cookie and nowhere else. What the page gets
      // back is who it is signed in as.
      const rest = { ...data };
      delete rest.session_token;
      return reply({ ...rest, signed_in: true }, 200, sessionCookie(token, secureCookies(request)));
    }
    if (route.session === "close") {
      return reply({ ...data, signed_in: false }, 200, clearedCookie(secureCookies(request)));
    }
    return reply(data, 200);
  } catch (error) {
    return reply(
      { error: error instanceof BffError ? error.message : "engine unavailable" },
      503,
    );
  }
}

export async function GET(request: Request, context: { params: Promise<{ path: string[] }> }) {
  return handle(request, (await context.params).path ?? [], "GET");
}

export async function POST(request: Request, context: { params: Promise<{ path: string[] }> }) {
  return handle(request, (await context.params).path ?? [], "POST");
}
