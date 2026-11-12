import { test, expect, type Page, type BrowserContext } from "@playwright/test";
import { Host } from "./support/host";

/**
 * The MVP in a real browser, against a real engine.
 *
 * Nothing is stubbed and nothing is simulated except the market itself: the
 * deployment is synthetic and says so, the broker is the offline simulator,
 * and the host agent is the real CLI running as its own process.
 */

const PASSWORD = "correct-horse-battery";
let serial = 0;
const address = (name: string) => `e2e-${name}-${Date.now()}-${serial++}@example.test`;

async function register(page: Page, email: string) {
  await page.goto("/account");
  await page.getByRole("button", { name: "I need an account" }).click();
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("My VSignal account")).toBeVisible();
  await expect(page.getByText(`Signed in as ${email}`)).toBeVisible();
}

async function signIn(page: Page, email: string) {
  await page.goto("/account");
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByText("My VSignal account")).toBeVisible();
}

/** The timeframe switch at the top of the console. */
async function showTimeframe(page: Page, timeframe: "M15" | "H1") {
  await page.getByRole("button", { name: timeframe, exact: true }).first().click();
  await expect(page.getByText(`${timeframe} monitoring`)).toBeVisible();
}

async function approveAndMonitor(page: Page, timeframe: "M15" | "H1") {
  await showTimeframe(page, timeframe);
  await page.getByRole("button", { name: "Install synthetic approval" }).click();
  await expect(page.getByText(`A labelled synthetic ${timeframe} approval is installed.`))
    .toBeVisible();
  await page.getByRole("button", { name: "Start automatic monitoring" }).click();
  await expect(page.getByText(`Automatic ${timeframe} monitoring is on`, { exact: false }))
    .toBeVisible();
}

/** Enroll the host the way an account holder does: from the page. */
async function enrollHost(page: Page, host: Host) {
  await page.getByRole("button", { name: "Enroll a host" }).click();
  const printed = await page.getByText(/python -m mt5\.vsignal_agent enroll --code/).innerText();
  const code = printed.split("--code").at(-1)!.trim();
  expect(code.length).toBeGreaterThan(8);
  const issued = host.enroll(code);
  expect(issued.result).toBe("ENROLLED");
  // The token the host now holds never appeared in the browser.
  expect(await page.content()).not.toContain(issued.agent_token);
  return issued;
}

async function armExecution(page: Page, timeframes: ("M15" | "H1")[]) {
  await page.getByRole("button", { name: "Connect simulated account" }).click();
  await expect(page.getByText("The simulated account is connected.")).toBeVisible();
  const automatic = page.getByRole("group", { name: "Automatic entry" });
  await page.getByRole("combobox", { name: "Execution" }).selectOption("SIMULATED");
  await automatic
    .getByRole("checkbox", {
      name: "Enter automatically when a decision and every risk gate allow it",
    })
    .check();
  for (const frame of timeframes) {
    await automatic.getByRole("checkbox", { name: frame, exact: true }).check();
  }
  await page.getByRole("button", { name: "Save execution settings" }).click();
  await expect(page.getByText("Execution settings saved.")).toBeVisible();
}

/** The engine itself, as a host reaches it: no browser, no proxy. */
async function asHost(
  context: BrowserContext, token: string, device: string,
): Promise<number> {
  const answer = await context.request.post(
    "http://127.0.0.1:8099/api/platform/agent/heartbeat",
    {
      data: { status: "RUNNING", scheduler: null },
      headers: { Authorization: `Bearer ${token}`, "X-VSignal-Device": device },
      failOnStatusCode: false,
    },
  );
  return answer.status();
}

/** The order ledger as the page shows it, never any other table. */
const orders = (page: Page) =>
  page.locator('table:has(caption:text("order intents"))').locator("tbody tr");

/** What the browser can reach without the page: the proxy's own answers. */
async function proxy(context: BrowserContext, path: string, method = "GET") {
  const answer = await context.request.fetch(`http://127.0.0.1:3177/api/platform/${path}`, {
    method,
    ...(method === "POST" ? { data: {}, headers: { origin: "http://127.0.0.1:3177" } } : {}),
    failOnStatusCode: false,
  });
  return answer.status();
}

test("registration, a session that survives a refresh, sign-out and sign-in", async ({
  page, context,
}) => {
  const email = address("identity");
  await register(page, email);

  // The session is a cookie the page cannot read, and no token is stored.
  const [cookie] = (await context.cookies()).filter((item) => item.name === "vsignal_session");
  expect(cookie.httpOnly).toBe(true);
  expect(cookie.sameSite).toBe("Strict");
  expect(await page.evaluate(() => JSON.stringify(window.localStorage))).toBe("{}");
  expect(await page.evaluate(() => document.cookie)).not.toContain("vsignal_session");

  await page.reload();
  await expect(page.getByText("My VSignal account")).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();

  await signIn(page, email);
  await expect(page.getByText("My VSignal account")).toBeVisible();
});

test("a wrong password is refused without saying which part was wrong", async ({ page }) => {
  const email = address("wrong");
  await register(page, email);
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill("not-the-password-at-all");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByText("My VSignal account")).toHaveCount(0);
});

test("a host observes, the backend decides, and a simulated entry appears with SL and TP",
  async ({ page }) => {
    const email = address("pipeline");
    const host = new Host("pipeline");
    await register(page, email);
    await expect(page.getByText(/Synthetic deployment/)).toBeVisible();

    await approveAndMonitor(page, "M15");
    await enrollHost(page, host);
    await armExecution(page, ["M15"]);

    // Nothing has observed yet: the page says so rather than inventing a state.
    await showTimeframe(page, "M15");
    await expect(page.getByText("No cycle has been recorded")).toBeVisible();

    // The host runs. The browser is not involved in any of it.
    const outcome = host.observe(["M15"]);
    expect(outcome.result).toBe("STOPPED");
    // The host's own durable state says what it did: one verified cycle.
    const status = host.status() as {
      state: string;
      timeframes: Record<string, { last_outcome: string; cycles_recorded: number }>;
    };
    expect(status.state).toBe("STOPPED");
    expect(status.timeframes.M15.last_outcome).toBe("VERIFIED");
    expect(status.timeframes.M15.cycles_recorded).toBe(1);

    await page.reload();
    await showTimeframe(page, "M15");
    await expect(page.getByText("RUNNING", { exact: true })).toBeVisible();
    await expect(page.getByText("VERIFIED", { exact: true }).first()).toBeVisible();

    // The entry: automatic, with a stop and a target, on the simulated account.
    await expect(orders(page)).toHaveCount(1);
    const row = orders(page).first();
    await expect(row).toContainText("OPEN");
    await expect(row).toContainText("AUTO");
    await expect(row).toContainText("M15");
    // SL / TP are both present, as numbers, never a dash.
    const stops = (await row.locator("td").nth(4).innerText()).split("/");
    expect(stops).toHaveLength(2);
    for (const level of stops) expect(Number(level.trim())).toBeGreaterThan(0);

    // Alerts were recorded, and the page states that nothing is sent.
    await expect(page.getByText("RECORD_ONLY.")).toBeVisible();

    // Performance counts what the ledger holds, and says what it cannot say.
    await expect(page.getByText(/Forward.*backtest|backtest/i).first()).toBeVisible();
  });

test("the kill switch stops new entries, and revoking a host stops it reaching the account",
  async ({ page }) => {
    const email = address("risk");
    const host = new Host("risk");
    await register(page, email);
    await approveAndMonitor(page, "M15");
    await enrollHost(page, host);
    await armExecution(page, ["M15"]);
    host.observe(["M15"]);

    await page.reload();
    await page.getByRole("button", { name: "Engage kill switch" }).click();
    await expect(page.getByRole("button", { name: "Release kill switch" })).toBeVisible();
    // Execution cannot be re-armed while it is engaged.
    await expect(page.getByRole("button", { name: "Save execution settings" })).toBeDisabled();

    // Another observation is still recorded; no new entry is attempted.
    const before = await orders(page).count();
    host.observe(["M15"]);
    await page.reload();
    await expect(page.getByText("My VSignal account")).toBeVisible();
    await expect(orders(page)).toHaveCount(before);

    // Revoking the host ends its authorization immediately: the credential
    // that worked a moment ago is refused by the engine itself.
    expect(await asHost(page.context(), host.token, host.device)).toBe(200);
    await page.getByRole("button", { name: "Revoke" }).first().click();
    await expect(page.getByText("REVOKED", { exact: true })).toBeVisible();
    expect(await asHost(page.context(), host.token, host.device)).toBe(401);
    // And the loop it drives observes nothing: it refuses before any capture.
    host.attempt(["M15"]);
    await page.reload();
    await expect(page.getByText("My VSignal account")).toBeVisible();
    await expect(orders(page)).toHaveCount(before);
  });

test("two accounts on one deployment see only their own account", async ({ browser }) => {
  const first = await browser.newContext();
  const second = await browser.newContext();
  const pageOne = await first.newPage();
  const pageTwo = await second.newPage();
  const emailOne = address("tenant-one");
  const emailTwo = address("tenant-two");
  const hostOne = new Host("tenant-one");
  const hostTwo = new Host("tenant-two");

  await register(pageOne, emailOne);
  await register(pageTwo, emailTwo);

  await approveAndMonitor(pageOne, "M15");
  await enrollHost(pageOne, hostOne);
  await armExecution(pageOne, ["M15"]);
  hostOne.observe(["M15"]);

  // The second account monitors but arms nothing, so it must have no entry.
  await approveAndMonitor(pageTwo, "H1");
  await enrollHost(pageTwo, hostTwo);
  hostTwo.observe(["H1"]);

  await pageOne.reload();
  await expect(pageOne.getByText(`Signed in as ${emailOne}`)).toBeVisible();
  await expect(pageOne.getByText(emailTwo)).toHaveCount(0);
  await expect(orders(pageOne).first()).toContainText("AUTO");

  await pageTwo.reload();
  await expect(pageTwo.getByText(`Signed in as ${emailTwo}`)).toBeVisible();
  await expect(pageTwo.getByText(emailOne)).toHaveCount(0);
  await expect(pageTwo.getByText("No order intent has been recorded")).toBeVisible();
  // Its own H1 observation is there; the other account's M15 one is not.
  await showTimeframe(pageTwo, "H1");
  await expect(pageTwo.getByText("RUNNING", { exact: true })).toBeVisible();
  await showTimeframe(pageTwo, "M15");
  await expect(pageTwo.getByText("STOPPED", { exact: true })).toBeVisible();

  // One account's host cannot act for the other: each token is valid, and
  // each device is valid, but a token is only a credential together with the
  // device it enrolled with.
  expect(await asHost(first, hostOne.token, hostOne.device)).toBe(200);
  expect(await asHost(second, hostTwo.token, hostTwo.device)).toBe(200);
  expect(await asHost(first, hostOne.token, hostTwo.device)).toBe(401);
  expect(await asHost(second, hostTwo.token, hostOne.device)).toBe(401);

  await first.close();
  await second.close();
});

test("an invalid session, no session and the agent routes reach nothing", async ({
  page, context,
}) => {
  const email = address("session");
  await register(page, email);

  // A tampered or expired cookie is not a session: the page asks for one.
  await context.addCookies([
    {
      name: "vsignal_session",
      value: "x".repeat(43),
      domain: "127.0.0.1",
      path: "/",
      httpOnly: true,
      sameSite: "Strict",
    },
  ]);
  await page.goto("/account");
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();

  const anonymous = await page.context().browser()!.newContext();
  expect(await proxy(anonymous, "dashboard")).toBe(401);
  expect(await proxy(anonymous, "performance")).toBe(401);
  // No agent route is reachable from a browser at all, signed in or not.
  for (const route of ["agent-observation", "agent-heartbeat", "agent-challenge", "agent"]) {
    expect(await proxy(anonymous, route, "POST")).toBe(404);
    expect(await proxy(context, route, "POST")).toBe(404);
  }
  // A mutation with no same-origin Origin is refused before the engine.
  const forged = await anonymous.request.post("http://127.0.0.1:3177/api/platform/monitoring", {
    data: { timeframe: "M15", enabled: true },
    headers: { origin: "http://evil.example" },
    failOnStatusCode: false,
  });
  expect(forged.status()).toBe(403);
  await anonymous.close();
});
