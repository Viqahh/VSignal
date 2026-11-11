// The browser's half of a platform session.
//
// The session token never reaches client JavaScript: the proxy under
// app/api/platform puts it in an httpOnly cookie and reads it back out on
// every request. A page therefore has no token to leak, to log, or to be
// read out of by a script that should not have it.
//
// Server-only, like lib/server/engineFetch.ts: imported from Route Handlers
// under app/api/ and from nothing else. tests/unit/boundaries.test.ts is the
// structural guard.

export const SESSION_COOKIE = "vsignal_session";
/** Twelve hours, matching the engine's own session lifetime. */
export const SESSION_MAX_AGE_SECONDS = 12 * 60 * 60;

export function sessionCookie(token: string, secure: boolean): string {
  const parts = [
    `${SESSION_COOKIE}=${token}`,
    "Path=/",
    "HttpOnly",
    // Strict, not Lax: no cross-site request may carry this session, which is
    // what makes the origin check below a second line rather than the only one.
    "SameSite=Strict",
    `Max-Age=${SESSION_MAX_AGE_SECONDS}`,
  ];
  if (secure) parts.push("Secure");
  return parts.join("; ");
}

export function clearedCookie(secure: boolean): string {
  const parts = [`${SESSION_COOKIE}=`, "Path=/", "HttpOnly", "SameSite=Strict", "Max-Age=0"];
  if (secure) parts.push("Secure");
  return parts.join("; ");
}

/** The token this request carries, or an empty string. Never a partial match. */
export function readSession(cookieHeader: string | null): string {
  for (const pair of (cookieHeader ?? "").split(";")) {
    const index = pair.indexOf("=");
    if (index < 0) continue;
    if (pair.slice(0, index).trim() === SESSION_COOKIE) return pair.slice(index + 1).trim();
  }
  return "";
}
