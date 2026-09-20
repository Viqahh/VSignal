import { randomBytes } from "node:crypto";
import type { NextRequest } from "next/server";
import type { NextResponse } from "next/server";

/**
 * Anonymous browser-scoped History capability cookie (A5, D99).
 *
 * **This is explicitly NOT full account authentication.** It provides
 * browser-scoped History isolation only -- not real identity, tenant
 * security, cross-device sync, account recovery, or session revocation.
 * See docs/A5_HISTORY_JOURNAL.md for the full non-claim. A7 must
 * introduce real authenticated identity and an anonymous-history claim/
 * migration strategy.
 *
 * The BFF owns this cookie entirely: it is never set or read by client
 * JavaScript, and its raw value is forwarded to the engine only
 * server-to-server as `X-VSignal-History-Session` -- the engine derives
 * and stores only a one-way `owner_key`, never the raw bearer value.
 */
export const HISTORY_SESSION_COOKIE_NAME = "vsignal_history_session";
export const HISTORY_SESSION_REQUEST_HEADER_NAME = "X-VSignal-History-Session";

const SESSION_RAW_BYTES = 32;

/** Documented finite lifetime -- 180 days. Not a claim of permanent
 * identity; see the module docstring and product copy in `/history`. */
export const HISTORY_SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 180;

export function generateHistorySessionValue(): string {
  return randomBytes(SESSION_RAW_BYTES).toString("base64url");
}

export function readHistorySessionCookie(request: NextRequest): string | null {
  return request.cookies.get(HISTORY_SESSION_COOKIE_NAME)?.value ?? null;
}

/**
 * Attach (or refresh) the HttpOnly session cookie on an outgoing BFF
 * response. `Secure` is only set in production so local HTTP development
 * still works; the cookie is never readable by browser JavaScript
 * (`httpOnly: true`) and never sent cross-site (`sameSite: "lax"`).
 */
export function attachHistorySessionCookie(response: NextResponse, value: string): void {
  response.cookies.set(HISTORY_SESSION_COOKIE_NAME, value, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: process.env.NODE_ENV === "production",
    maxAge: HISTORY_SESSION_MAX_AGE_SECONDS,
  });
}

/**
 * Resolve the session value to forward to the engine for this request,
 * generating a new one if this browser has none yet. Returns both the
 * value and whether it is new so the caller knows whether to attach a
 * `Set-Cookie` on the response.
 */
export function resolveHistorySession(request: NextRequest): {
  value: string;
  isNew: boolean;
} {
  const existing = readHistorySessionCookie(request);
  if (existing !== null) {
    return { value: existing, isNew: false };
  }
  return { value: generateHistorySessionValue(), isNew: true };
}
