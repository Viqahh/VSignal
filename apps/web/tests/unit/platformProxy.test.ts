import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET, POST } from "../../app/api/platform/[...path]/route";
import { SESSION_COOKIE, readSession } from "../../lib/server/platformSession";

const context = (path: string[]) => ({ params: Promise.resolve({ path }) });

const SESSION = "s".repeat(40);

function request(
  action: string,
  method: "GET" | "POST",
  options: { cookie?: string; origin?: string; body?: unknown; host?: string; account?: string } = {},
) {
  const host = options.host ?? "localhost";
  const headers: Record<string, string> = {};
  if (options.cookie !== undefined) headers.cookie = options.cookie;
  if (options.account !== undefined) headers["X-VSignal-Account"] = options.account;
  if (method === "POST") headers.origin = options.origin ?? `http://${host}`;
  return new Request(`http://${host}/api/platform/${action}`, {
    method,
    headers,
    ...(options.body === undefined ? {} : { body: JSON.stringify(options.body) }),
  });
}

const engineAnswer = (body: unknown, status = 200) =>
  Promise.resolve(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );

describe("platform BFF", () => {
  const fetchMock = vi.fn();
  beforeEach(() => {
    process.env.VSIGNAL_PLATFORM_ENABLED = "true";
    process.env.VSIGNAL_ENGINE_BASE_URL = "http://127.0.0.1:8000";
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    delete process.env.VSIGNAL_PLATFORM_ENABLED;
    delete process.env.VSIGNAL_ENGINE_BASE_URL;
  });

  it("is a real 404 while the platform is switched off", async () => {
    delete process.env.VSIGNAL_PLATFORM_ENABLED;
    expect((await GET(request("dashboard", "GET"), context(["dashboard"]))).status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("serves only the actions on the allow-list", async () => {
    for (const action of ["auth", "agent", "agent/observation", "anything"]) {
      const answer = await GET(request(action, "GET"), context(action.split("/")));
      expect(answer.status).toBe(404);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("never proxies an agent route, so no agent credential reaches a browser", async () => {
    for (const action of ["agent-observation", "agent-challenge", "agent-heartbeat"]) {
      const answer = await POST(
        request(action, "POST", { cookie: `${SESSION_COOKIE}=${SESSION}`, body: {} }),
        context([action]),
      );
      expect(answer.status).toBe(404);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses a cross-origin mutation before the engine is reached", async () => {
    const answer = await POST(
      request("monitoring", "POST", {
        cookie: `${SESSION_COOKIE}=${SESSION}`,
        origin: "https://evil.example",
        body: { timeframe: "M15", enabled: true },
      }),
      context(["monitoring"]),
    );
    expect(answer.status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses an authenticated action with no session cookie", async () => {
    const answer = await GET(request("dashboard", "GET"), context(["dashboard"]));
    expect(answer.status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("keeps shadow on the signed-in local browser only", async () => {
    const cookie = `${SESSION_COOKIE}=${SESSION}`;
    const account = "a".repeat(32);
    expect((await GET(request("shadow", "GET", { cookie, host: "public.example" }), context(["shadow"]))).status).toBe(403);
    expect((await GET(request("shadow", "GET"), context(["shadow"]))).status).toBe(401);
    expect((await GET(request("shadow", "GET", { cookie }), context(["shadow"]))).status).toBe(409);
    expect(fetchMock).not.toHaveBeenCalled();
    fetchMock.mockReturnValue(engineAnswer({ state: "UNAVAILABLE" }));
    expect((await GET(request("shadow", "GET", { cookie, account }), context(["shadow"]))).status).toBe(200);
    expect(fetchMock.mock.calls[0][0]).toContain("/api/platform/shadow");
    expect(fetchMock.mock.calls[0][1].headers["X-VSignal-Account"]).toBe(account);
  });

  it("forwards authenticated broker Check Now with a validated timeframe", async () => {
    fetchMock.mockReturnValue(engineAnswer({ monitoring: {} }));
    const checked = await POST(
      request("check-now?timeframe=H1", "POST", { cookie: `${SESSION_COOKIE}=${SESSION}` }),
      context(["check-now"]),
    );
    expect(checked.status).toBe(200);
    expect(fetchMock.mock.calls[0][0]).toContain("/api/platform/check-now?timeframe=H1");
    expect((fetchMock.mock.calls[0][1] as { headers: Record<string, string> }).headers.Authorization)
      .toBe(`Bearer ${SESSION}`);
    expect((await POST(
      request("check-now?timeframe=M5", "POST", { cookie: `${SESSION_COOKIE}=${SESSION}` }),
      context(["check-now"]),
    )).status).toBe(400);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("moves a new session token into an httpOnly cookie and never returns it", async () => {
    fetchMock.mockReturnValue(
      engineAnswer({ session_token: SESSION, email: "person@example.test" }),
    );
    const answer = await POST(
      request("login", "POST", { body: { email: "person@example.test", password: "x".repeat(12) } }),
      context(["login"]),
    );
    expect(answer.status).toBe(200);
    const payload = (await answer.json()) as Record<string, unknown>;
    expect(payload.session_token).toBeUndefined();
    expect(payload).toMatchObject({ email: "person@example.test", signed_in: true });
    const cookie = answer.headers.get("set-cookie") ?? "";
    expect(cookie).toContain(`${SESSION_COOKIE}=${SESSION}`);
    expect(cookie).toContain("HttpOnly");
    expect(cookie).toContain("SameSite=Strict");
  });

  it("shows a useful login error without setting a session", async () => {
    fetchMock.mockReturnValue(engineAnswer({ detail: "invalid credentials" }, 401));
    const answer = await POST(
      request("login", "POST", { body: { email: "person@example.test", password: "wrong-password" } }),
      context(["login"]),
    );
    expect(answer.status).toBe(401);
    expect(await answer.json()).toEqual({ error: "Email atau kata sandi salah." });
    expect(answer.headers.get("set-cookie")).toBeNull();
  });

  it("marks the cookie Secure anywhere but a plain-http local origin", async () => {
    fetchMock.mockReturnValue(engineAnswer({ session_token: SESSION, email: "a@b.test" }));
    const local = await POST(
      request("login", "POST", { body: { email: "a@b.test", password: "x".repeat(12) } }),
      context(["login"]),
    );
    expect(local.headers.get("set-cookie")).not.toContain("Secure");

    fetchMock.mockReturnValue(engineAnswer({ session_token: SESSION, email: "a@b.test" }));
    const deployed = await POST(
      request("login", "POST", {
        host: "vsignal.example",
        body: { email: "a@b.test", password: "x".repeat(12) },
      }),
      context(["login"]),
    );
    expect(deployed.headers.get("set-cookie")).toContain("Secure");
  });

  it("sends the cookie's session as the engine bearer, never a header the page set", async () => {
    fetchMock.mockReturnValue(engineAnswer({ monitoring: {}, email: "a@b.test" }));
    const answer = await GET(
      request("dashboard", "GET", { cookie: `other=1; ${SESSION_COOKIE}=${SESSION}; x=2` }),
      context(["dashboard"]),
    );
    expect(answer.status).toBe(200);
    const [, init] = fetchMock.mock.calls[0] as [string, { headers: Record<string, string> }];
    expect(init.headers.Authorization).toBe(`Bearer ${SESSION}`);
  });

  it("proxies Demo UAT preview only for the signed-in owner and keeps submit same-origin", async () => {
    expect((await GET(request("demo-uat-preview", "GET"), context(["demo-uat-preview"]))).status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();

    fetchMock.mockReturnValue(engineAnswer({ account_masked: "****1234", side: "BUY" }));
    const preview = await GET(
      request("demo-uat-preview", "GET", { cookie: `${SESSION_COOKIE}=${SESSION}` }),
      context(["demo-uat-preview"]),
    );
    expect(preview.status).toBe(200);
    expect(preview.headers.get("cache-control")).toBe("no-store");
    expect(fetchMock.mock.calls[0][0]).toContain("/api/platform/exec/demo-uat/preview");

    const blocked = await POST(
      request("demo-uat-submit", "POST", {
        cookie: `${SESSION_COOKIE}=${SESSION}`, origin: "https://evil.example",
      }),
      context(["demo-uat-submit"]),
    );
    expect(blocked.status).toBe(403);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("keeps the manual Demo transport smoke preview and submit owner-only", async () => {
    expect((await POST(
      request("demo-smoke-preview", "POST", { body: { side: "BUY" } }),
      context(["demo-smoke-preview"]),
    )).status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();

    fetchMock.mockReturnValue(engineAnswer({ origin: "DEMO_TRANSPORT_SMOKE", ready: false }));
    const preview = await POST(
      request("demo-smoke-preview", "POST", {
        cookie: `${SESSION_COOKIE}=${SESSION}`, body: { side: "BUY" },
      }),
      context(["demo-smoke-preview"]),
    );
    expect(preview.status).toBe(200);
    expect(fetchMock.mock.calls[0][0]).toContain("/api/platform/exec/demo-smoke/preview");

    expect((await POST(
      request("demo-smoke-submit", "POST", {
        cookie: `${SESSION_COOKIE}=${SESSION}`, origin: "https://evil.example",
      }),
      context(["demo-smoke-submit"]),
    )).status).toBe(403);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("clears the cookie when the engine says the session is gone", async () => {
    fetchMock.mockReturnValue(engineAnswer({ detail: "sign in required" }, 401));
    const answer = await GET(
      request("dashboard", "GET", { cookie: `${SESSION_COOKIE}=${SESSION}` }),
      context(["dashboard"]),
    );
    expect(answer.status).toBe(401);
    expect(answer.headers.get("set-cookie")).toContain(`${SESSION_COOKIE}=;`);
    expect(answer.headers.get("set-cookie")).toContain("Max-Age=0");
  });

  it("clears the cookie on sign-out", async () => {
    fetchMock.mockReturnValue(engineAnswer({ state: "SIGNED_OUT" }));
    const answer = await POST(
      request("logout", "POST", { cookie: `${SESSION_COOKIE}=${SESSION}` }),
      context(["logout"]),
    );
    expect(answer.status).toBe(200);
    expect(await answer.json()).toMatchObject({ signed_in: false });
    expect(answer.headers.get("set-cookie")).toContain("Max-Age=0");
  });

  it("passes an engine refusal through with its own status and detail", async () => {
    fetchMock.mockReturnValue(engineAnswer({ detail: "the kill switch is engaged" }, 409));
    const answer = await POST(
      request("exec-settings", "POST", {
        cookie: `${SESSION_COOKIE}=${SESSION}`,
        body: { mode: "SIMULATED" },
      }),
      context(["exec-settings"]),
    );
    expect(answer.status).toBe(409);
    expect(await answer.json()).toEqual({ error: "the kill switch is engaged" });
  });

  it("refuses an oversized or malformed body before the engine is reached", async () => {
    const oversized = new Request("http://localhost/api/platform/monitoring", {
      method: "POST",
      headers: { origin: "http://localhost", cookie: `${SESSION_COOKIE}=${SESSION}` },
      body: JSON.stringify({ padding: "x".repeat(9000) }),
    });
    expect((await POST(oversized, context(["monitoring"]))).status).toBe(413);

    const malformed = new Request("http://localhost/api/platform/monitoring", {
      method: "POST",
      headers: { origin: "http://localhost", cookie: `${SESSION_COOKIE}=${SESSION}` },
      body: "[1,2,3]",
    });
    expect((await POST(malformed, context(["monitoring"]))).status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses the wrong method for an allow-listed action", async () => {
    expect((await GET(request("monitoring", "GET"), context(["monitoring"]))).status).toBe(405);
    expect(
      (await POST(request("dashboard", "POST", { cookie: `${SESSION_COOKIE}=${SESSION}` }),
        context(["dashboard"]))).status,
    ).toBe(405);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("never caches an account answer", async () => {
    fetchMock.mockReturnValue(engineAnswer({ monitoring: {} }));
    const answer = await GET(
      request("dashboard", "GET", { cookie: `${SESSION_COOKIE}=${SESSION}` }),
      context(["dashboard"]),
    );
    expect(answer.headers.get("cache-control")).toBe("no-store");
  });
});

describe("session cookie reading", () => {
  it("matches the whole cookie name and nothing that merely contains it", () => {
    expect(readSession(`${SESSION_COOKIE}=abc`)).toBe("abc");
    expect(readSession(`other=1; ${SESSION_COOKIE}=abc; third=2`)).toBe("abc");
    expect(readSession(`not_${SESSION_COOKIE}=abc`)).toBe("");
    expect(readSession(`${SESSION_COOKIE}_other=abc`)).toBe("");
    expect(readSession(null)).toBe("");
    expect(readSession("")).toBe("");
  });
});
