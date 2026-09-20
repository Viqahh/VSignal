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

/**
 * D100 (Finding 7): the BFF-side syntax contract for the exact cookie
 * value it itself generates -- canonical unpadded base64url, decoding
 * to exactly `SESSION_RAW_BYTES` (32) raw bytes. A cookie that fails
 * this check (absent, corrupted, hand-edited, or left over from some
 * earlier/foreign format) must never be forwarded to the engine as if
 * it were a real session -- that would leave the browser permanently
 * stuck receiving `INVALID_HISTORY_SESSION` forever, since the BFF
 * would keep reusing and re-sending the same unusable value. Node's
 * `Buffer` base64url codec already rejects the standard `+`/`/`
 * alphabet and padding by construction (it decodes the urlsafe
 * alphabet only), so a round-trip re-encode check is sufficient here to
 * reject any non-canonical alternate encoding of the same bytes.
 */
const BASE64URL_DISALLOWED = /[+/=]/;

export function isValidHistorySessionCookieValue(value: string): boolean {
  // Node's Buffer base64url codec is lenient (it silently skips/ignores
  // characters outside its alphabet instead of throwing), so the
  // standard-alphabet/padding characters are rejected explicitly first
  // -- the round-trip check below alone would also catch most such
  // cases, but this makes the rejection reason unambiguous and mirrors
  // the engine's own strict decoder.
  if (!value || BASE64URL_DISALLOWED.test(value)) return false;
  const decoded = Buffer.from(value, "base64url");
  if (decoded.length !== SESSION_RAW_BYTES) return false;
  return decoded.toString("base64url") === value;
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
 * Resolve the session value to forward to the engine for this request:
 * generates a new one if this browser has none yet, reuses an existing
 * one if it is syntactically valid, and **rotates** to a fresh secure
 * value if the existing cookie is malformed (D100 Finding 7) — a
 * corrupted, hand-tampered, or foreign-format cookie is never repaired
 * or forwarded as if it were a real session; forwarding it as-is would
 * make every subsequent History request permanently fail with
 * `INVALID_HISTORY_SESSION`, since the BFF would keep re-sending the
 * same unusable value forever. Returns both the value and whether it is
 * new (freshly generated or rotated) so the caller knows whether to
 * attach a `Set-Cookie` on the response.
 */
export function resolveHistorySession(request: NextRequest): {
  value: string;
  isNew: boolean;
} {
  const existing = readHistorySessionCookie(request);
  if (existing !== null && isValidHistorySessionCookieValue(existing)) {
    return { value: existing, isNew: false };
  }
  return { value: generateHistorySessionValue(), isNew: true };
}
