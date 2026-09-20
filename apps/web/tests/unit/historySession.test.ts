import { describe, expect, it } from "vitest";
import { NextRequest } from "next/server";
import {
  HISTORY_SESSION_COOKIE_NAME,
  generateHistorySessionValue,
  isValidHistorySessionCookieValue,
  resolveHistorySession,
} from "../../lib/server/historySession";

function reqWithCookie(cookie?: string): NextRequest {
  const headers = new Headers();
  if (cookie) headers.set("cookie", `${HISTORY_SESSION_COOKIE_NAME}=${cookie}`);
  return new NextRequest("http://localhost/api/history", { headers });
}

describe("D100 Finding 7 — History session cookie validation/rotation", () => {
  it("a freshly generated cookie value validates", () => {
    expect(isValidHistorySessionCookieValue(generateHistorySessionValue())).toBe(true);
  });

  it("'abc123' is NOT accepted as a reusable session", () => {
    expect(isValidHistorySessionCookieValue("abc123")).toBe(false);
  });

  it("a padded / standard-base64 cookie is rejected", () => {
    const raw = Buffer.alloc(32, 7);
    expect(isValidHistorySessionCookieValue(raw.toString("base64"))).toBe(false);
  });

  it("a too-short cookie is rejected", () => {
    expect(isValidHistorySessionCookieValue(Buffer.alloc(16, 1).toString("base64url"))).toBe(false);
  });

  it("a too-long cookie is rejected", () => {
    expect(isValidHistorySessionCookieValue(Buffer.alloc(64, 1).toString("base64url"))).toBe(false);
  });

  it("empty string is rejected", () => {
    expect(isValidHistorySessionCookieValue("")).toBe(false);
  });

  it("resolveHistorySession: no cookie -> generates a new valid one, isNew=true", () => {
    const { value, isNew } = resolveHistorySession(reqWithCookie(undefined));
    expect(isNew).toBe(true);
    expect(isValidHistorySessionCookieValue(value)).toBe(true);
  });

  it("resolveHistorySession: valid existing cookie -> reused, isNew=false", () => {
    const existing = generateHistorySessionValue();
    const { value, isNew } = resolveHistorySession(reqWithCookie(existing));
    expect(isNew).toBe(false);
    expect(value).toBe(existing);
  });

  it("resolveHistorySession: malformed existing cookie -> rotated to a new valid value, isNew=true", () => {
    const { value, isNew } = resolveHistorySession(reqWithCookie("abc123"));
    expect(isNew).toBe(true);
    expect(value).not.toBe("abc123");
    expect(isValidHistorySessionCookieValue(value)).toBe(true);
  });

  it("resolveHistorySession: a padded/foreign-format cookie also rotates", () => {
    const foreign = Buffer.alloc(32, 9).toString("base64");
    const { value, isNew } = resolveHistorySession(reqWithCookie(foreign));
    expect(isNew).toBe(true);
    expect(value).not.toBe(foreign);
  });
});
