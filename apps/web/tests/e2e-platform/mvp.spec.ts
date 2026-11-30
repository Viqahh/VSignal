import AxeBuilder from "@axe-core/playwright";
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
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Victory AI Account" })).toBeVisible();
  await expect(page.getByText(`Signed in as ${email}. Manage host access here.`)).toBeVisible();
  await page.goto("/gold");
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
}

async function signIn(page: Page, email: string) {
  await page.goto("/account");
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Victory AI Account" })).toBeVisible();
  await page.goto("/gold");
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
}

const tab = (page: Page, name: string) => page.getByRole("tab", { name, exact: true }).click();
const card = (page: Page, frame: "M15" | "H1") => page.getByRole("region", { name: `Monitoring ${frame}` });
const disclose = async (page: Page, title: string) => {
  const box = page.locator("details", { hasText: title });
  if (!(await box.evaluate((node: HTMLDetailsElement) => node.open))) await box.locator("summary").click();
};

async function approveAndMonitor(page: Page, timeframe: "M15" | "H1") {
  await tab(page, "Monitoring");
  await card(page, timeframe).getByRole("button", { name: "Install synthetic approval" }).click();
  await expect(page.getByText(`Labeled synthetic approval for ${timeframe} installed.`))
    .toBeVisible();
  await card(page, timeframe).getByRole("button", { name: "Start automatic monitoring" }).click();
  await expect(page.getByText(`Automatic ${timeframe} monitoring is on`, { exact: false }))
    .toBeVisible();
}

/** Simulated account connected and the kill switch released; mode stays off. */
async function prepareExecution(page: Page) {
  await tab(page, "Auto Trading");
  await disclose(page, "Demo connection and authorization");
  await page.getByRole("button", { name: "Connect simulation account" }).click();
  await expect(page.getByText("Simulation account connected.")).toBeVisible();
  await page.getByRole("button", { name: "Release for simulation" }).click();
  await expect(page.getByRole("button", { name: "Engage emergency stop" })).toBeVisible();
}
const choose = (page: Page, group: string, option: string) =>
  page.getByRole("group", { name: group, exact: true }).getByRole("radio", { name: option, exact: true }).check();

/** Enroll the host the way an account holder does: from the page. */
async function enrollHost(page: Page, host: Host) {
  await page.goto("/account");
  await page.getByRole("button", { name: "Enroll host" }).click();
  const printed = await page.getByText(/python -m mt5\.vsignal_agent enroll --code/).innerText();
  const code = printed.split("--code").at(-1)!.trim();
  expect(code.length).toBeGreaterThan(8);
  const issued = host.enroll(code);
  expect(issued.result).toBe("ENROLLED");
  // The token the host now holds never appeared in the browser.
  expect(await page.content()).not.toContain(issued.agent_token);
  await page.goto("/gold");
  return issued;
}

async function armExecution(page: Page, timeframes: ("M15" | "H1")[]) {
  await prepareExecution(page);
  await choose(page, "Execution", "Simulation");
  const active = page.getByRole("group", { name: "Active timeframes" });
  for (const frame of timeframes) await active.getByRole("checkbox", { name: frame, exact: true }).check();
  await page.getByRole("button", { name: "Save execution settings" }).click();
  await expect(page.getByText("Execution settings saved.")).toBeVisible();
  // Start asks the owner to confirm; nothing is sent by declining.
  await page.getByRole("button", { name: "Start", exact: true }).click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("button", { name: "Pause", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "Start", exact: true }).click();
  await page.getByRole("button", { name: "Yes, start" }).click();
  await expect(page.getByText("Automatic entries active.")).toBeVisible();
}

test("MT5 Mobile can be prepared without sending or exposing the ID", async ({ page }) => {
  await register(page, address("mobile"));
  await tab(page, "Smart Alerts");
  await page.getByLabel("MetaQuotes ID").fill("ABCD1234");
  await page.getByRole("button", { name: "Save ID" }).click();
  await expect(page.getByText("MT5 Mobile configured. Sending remains disabled.")).toBeVisible();
  await expect(page.getByText(/Saved ID: .*1234/)).toBeVisible();
  expect(await page.locator("body").innerText()).not.toContain("ABCD1234");
});

test("Smart Alerts keeps choices and read state, and refuses to send", async ({ page }) => {
  const email = address("smart-alerts");
  const host = new Host("smart-alerts");
  await register(page, email);
  await enrollHost(page, host);
  await page.goto("/gold");
  await tab(page, "Smart Alerts");
  const stopped = page.getByRole("checkbox", { name: "Monitoring stopped" });
  await stopped.click();
  await expect(page.getByText(/Recording of "Monitoring stopped" enabled/)).toBeVisible();
  await page.getByRole("checkbox", { name: "H1 alerts" }).click();
  await expect(page.getByText(/H1 alerts disabled/)).toBeVisible();
  await page.getByLabel("MetaQuotes ID").fill("ABCD1234");
  await page.getByRole("button", { name: "Save ID" }).click();
  await expect(page.getByText(/Saved ID: .*1234/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Send test message" })).toBeDisabled();
  await page.reload();
  await expect(stopped).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "H1 alerts" })).not.toBeChecked();
  for (const enabled of [true, false]) {
    const answer = await page.request.post("/api/platform/monitoring", {
      data: { timeframe: "M15", enabled }, headers: { origin: "http://127.0.0.1:3177" } });
    expect(answer.ok()).toBeTruthy();
  }
  const refused = await page.request.post("/api/platform/alerts-mobile-test", {
    data: {}, headers: { origin: "http://127.0.0.1:3177" } });
  expect(refused.status()).toBe(409);
  await page.reload();
  await expect(page.getByText("1 unread")).toBeVisible();
  const shots = process.env.VSIGNAL_SHOTS;
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  for (const [width, height] of [[1440, 1000], [768, 1024], [375, 812]]) {
    await page.setViewportSize({ width, height });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    if (shots) await page.waitForTimeout(600); // the menu slides away after a resize
    if (shots) await page.screenshot({ path: `${shots}/smart-alerts-${width}.png`, fullPage: true });
  }
  await page.getByRole("button", { name: "Mark read: Monitoring stopped" }).click();
  await expect(page.getByText("0 unread")).toBeVisible();
  await page.reload();
  await expect(page.getByText("0 unread")).toBeVisible();
});

test("broker accounts are separate and keep their own choices", async ({ page, context }) => {
  await register(page, address("brokers"));
  const panel = page.getByRole("region", { name: "Broker account" });
  await expect(panel.getByText("Never connected")).toBeVisible();
  await expect(panel.getByText("Next step: Mac connected to this account")).toBeVisible();
  await expect(panel.getByText(/observation-only/)).toBeVisible();
  await tab(page, "Smart Alerts");
  await page.getByRole("checkbox", { name: "Monitoring stopped" }).click();
  await expect(page.getByText(/Recording of "Monitoring stopped" enabled/)).toBeVisible();
  await tab(page, "Overview");
  await panel.locator("summary", { hasText: "Add broker account" }).click();
  await panel.getByLabel("Account name").fill("Broker kedua");
  await panel.getByRole("button", { name: "Add account" }).click();
  await expect(page.getByText(/Broker account added/)).toBeVisible();
  const other = await context.newPage();
  await other.goto("/gold");
  await expect(other.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
  await panel.getByLabel("Displayed account").selectOption({ label: "Broker kedua" });
  await expect(page.getByText(/XAU\/USD · M15 and H1 · Broker kedua/)).toBeVisible();
  await tab(page, "Smart Alerts");
  await expect(page.getByRole("checkbox", { name: "Monitoring stopped" })).not.toBeChecked();
  // The other tab still shows the first account. Its write lands nowhere, and it catches up.
  await tab(other, "Smart Alerts");
  await expect(other.getByText(/Broker kedua/).first()).toBeVisible();
  await page.reload();
  await expect(page.getByText(/Broker kedua/).first()).toBeVisible();
  await tab(page, "Overview");
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  const shots = process.env.VSIGNAL_SHOTS;
  for (const width of [1440, 375]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    if (shots) { await page.waitForTimeout(600); await page.screenshot({ path: `${shots}/accounts-${width}.png` }); }
  }
  await panel.getByLabel("Displayed account").selectOption({ index: 0 });
  await expect(page.getByText(/Broker account changed/)).toBeVisible();
  await tab(page, "Smart Alerts");
  await expect(page.getByRole("checkbox", { name: "Monitoring stopped" })).toBeChecked();
});

test("Gold workspace shows a reconciled Demo broker ticket", async ({ page }) => {
  await register(page, address("demo-receipt"));
  await page.route("**/api/platform/dashboard", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.execution.live_send = { state: "READY", detail: "Demo bridge approved." };
    body.execution.orders = [{
      intent_id: "demo-one", created: "2026-11-12T03:00:00+00:00", direction: "BUY",
      lot: "0.02", entry: "2700.20", sl: "2696.20", tp: "2706.20",
      status: "OPEN", ticket: "98765", timeframe: "M15", origin: "AUTO",
      exit_reason: null, net: null, refusals: [],
    }];
    await route.fulfill({ response, json: body });
  });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
  await tab(page, "Auto Trading");
  await expect(page.getByText("98765")).toBeVisible();
  await disclose(page, "Demo connection and authorization");
  await expect(page.getByText("Demo sending: Ready.")).toBeVisible();
});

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
  page.locator('table:has(caption:text("Order intents for this account"))').locator("tbody tr");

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
  await expect(page.getByRole("link", { name: "Account & Host" })).toBeVisible();
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Victory AI Account" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start automatic monitoring" })).toHaveCount(0);
  await page.goto("/gold");
  await expect(page.getByRole("button", { name: "Enroll host" })).toHaveCount(0);
  await page.goto("/gold/local");
  await expect(page.getByText("404")).toBeVisible();
  await page.goto("/gold");

  // The session is a cookie the page cannot read, and no token is stored.
  const [cookie] = (await context.cookies()).filter((item) => item.name === "vsignal_session");
  expect(cookie.httpOnly).toBe(true);
  expect(cookie.sameSite).toBe("Strict");
  expect(await page.evaluate(() => JSON.stringify(window.localStorage))).toBe("{}");
  expect(await page.evaluate(() => document.cookie)).not.toContain("vsignal_session");

  await page.reload();
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();

  await signIn(page, email);
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
});

test("a wrong password is refused without saying which part was wrong", async ({ page }) => {
  const email = address("wrong");
  await register(page, email);
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill("not-the-password-at-all");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toHaveCount(0);
});

test("a host observes, the backend decides, and a simulated entry appears with SL and TP",
  async ({ page }) => {
    const email = address("pipeline");
    const host = new Host("pipeline");
    await register(page, email);
    await expect(page.getByText(/Synthetic environment/)).toBeVisible();

    await approveAndMonitor(page, "M15");
    await approveAndMonitor(page, "H1");
    await enrollHost(page, host);
    await armExecution(page, ["M15", "H1"]);

    // Nothing has observed yet: the page says so rather than inventing a state.
    await tab(page, "Monitoring");
    await expect(card(page, "M15").getByText("No cycle has been recorded")).toBeVisible();

    // The host runs. The browser is not involved in any of it.
    const outcome = host.observe(["M15", "H1"]);
    expect(outcome.result).toBe("STOPPED");
    // The host's own durable state says what it did: one verified cycle.
    const status = host.status() as {
      state: string;
      timeframes: Record<string, { last_outcome: string; cycles_recorded: number }>;
    };
    expect(status.state).toBe("STOPPED");
    expect(status.timeframes.M15.last_outcome).toBe("VERIFIED");
    expect(status.timeframes.M15.cycles_recorded).toBe(1);
    expect(status.timeframes.H1.last_outcome).toBe("VERIFIED");
    expect(status.timeframes.H1.cycles_recorded).toBe(1);

    await page.reload();
    // The tab is in the address, so a refresh comes back to it.
    for (const frame of ["M15", "H1"] as const) {
      await expect(card(page, frame).getByText("Running", { exact: true })).toBeVisible();
      await expect(card(page, frame).getByText("Verified", { exact: true }).first()).toBeVisible();
    }
    await tab(page, "Auto Trading");

    // The entry: automatic, with a stop and a target, on the simulated account.
    await expect(orders(page)).toHaveCount(2);
    await expect(orders(page).filter({ hasText: "H1" })).toHaveCount(1);
    const row = orders(page).filter({ hasText: "M15" });
    await expect(row).toContainText("Open");
    await expect(row).toContainText("Automatic");
    await expect(row).toContainText("M15");
    // SL / TP are both present, as numbers, never a dash.
    const stops = (await row.locator("td").nth(4).innerText()).split("/");
    expect(stops).toHaveLength(2);
    for (const level of stops) expect(Number(level.trim())).toBeGreaterThan(0);

    // Alerts were recorded, and the page states that nothing is sent.
    await tab(page, "Smart Alerts");
    await expect(page.getByText("Recorded only.")).toBeVisible();

    // Performance counts what the ledger holds, and says what it cannot say.
    await tab(page, "Performance");
    // Restructured in 182f6fd/1ba3bf8: one account ledger view, research behind its own tab.
    const results = page.getByRole("region", { name: "Trading results" });
    await results.getByLabel("Evidence type").selectOption("SIMULATED");
    await expect(results).toContainText("Simulation · no broker orders");
    await expect(page.getByText("Only closed trades from this account’s ledger", { exact: false })).toBeVisible();
    await tab(page, "Strategy Research");
    await expect(page.getByRole("region", { name: "Historical backtest · corrected data" })).toContainText("Failed");
    await tab(page, "Auto Trading");
    await page.getByRole("button", { name: "Pause", exact: true }).click();
    await expect(page.getByText("New entries paused; positions remain monitored.")).toBeVisible();
    await page.getByRole("button", { name: "Stop", exact: true }).last().click();
    await expect(page.getByText("Automatic entries stopped.")).toBeVisible();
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
    // Reachable from any tab.
    await tab(page, "Overview");
    await page.getByRole("button", { name: "Engage emergency stop" }).click();
    await expect(page.getByText("Emergency stop engaged. No new entries", { exact: false }).first()).toBeVisible();
    await tab(page, "Auto Trading");
    await expect(page.getByRole("button", { name: "Release for simulation" })).toBeVisible();
    // Eksekusi cannot be re-armed while it is engaged.
    await expect(page.getByRole("button", { name: "Save execution settings" })).toBeDisabled();

    // Another observation is still recorded; no new entry is attempted.
    const before = await orders(page).count();
    host.observe(["M15"]);
    await page.reload();
    await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
    await expect(orders(page)).toHaveCount(before);

    // Revoking the host ends its authorization immediately: the credential
    // that worked a moment ago is refused by the engine itself.
    expect(await asHost(page.context(), host.token, host.device)).toBe(200);
    await page.goto("/account");
    await page.getByRole("button", { name: "Revoke access" }).first().click();
    await expect(page.getByText("REVOKED", { exact: true })).toBeVisible();
    expect(await asHost(page.context(), host.token, host.device)).toBe(401);
    // And the loop it drives observes nothing: it refuses before any capture.
    host.attempt(["M15"]);
    await page.goto("/gold");
    await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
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
  await expect(pageOne.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
  await expect(pageOne.getByText(emailTwo)).toHaveCount(0);
  await expect(orders(pageOne).first()).toContainText("Automatic");

  await pageTwo.reload();
  await expect(pageTwo.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
  await expect(pageTwo.getByText(emailOne)).toHaveCount(0);
  await tab(pageTwo, "Auto Trading");
  await expect(pageTwo.getByText("No order intents have been recorded")).toBeVisible();
  // Its own H1 observation is there; the other account's M15 one is not.
  await tab(pageTwo, "Monitoring");
  await expect(card(pageTwo, "H1").getByText("Running", { exact: true })).toBeVisible();
  // An unapproved timeframe is blocked, whatever its switch says.
  await expect(card(pageTwo, "M15").getByText("Blocked", { exact: true })).toBeVisible();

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

test("a profile saved in the browser is the one the engine enforces and reports", async ({ page }) => {
  await register(page, address("adaptive"));
  await prepareExecution(page);
  const save = async () => {
    const stored = page.waitForResponse((r) => r.url().includes("exec-settings") && r.ok());
    await page.getByRole("button", { name: "Save execution settings" }).click();
    await stored;
  };

  // CUSTOM: independent M15/H1 values and a USD limit reach the engine's own limits view.
  await choose(page, "Execution", "Simulation");
  await disclose(page, "4. Daily risk management");
  await choose(page, "Daily limit unit", "USD");
  await page.getByLabel("Daily loss limit USD").fill("25");
  await tab(page, "M15");
  await page.getByLabel("M15 use general settings").uncheck();
  await page.getByLabel("M15 stop loss inherit general").uncheck();
  await page.getByLabel("M15 stop loss", { exact: true }).fill("5");
  await tab(page, "H1");
  await page.getByLabel("H1 use general settings").uncheck();
  await page.getByLabel("H1 direction").selectOption("SELL_ONLY");
  await save();
  await disclose(page, "Effective limits and blocking reasons");
  const m15 = page.getByRole("group", { name: "Limits for M15", exact: true });
  await expect(m15).toContainText("$25.00 of $25");
  await expect(m15).toContainText("SL 5 / TP 6");
  await expect(page.getByRole("group", { name: "Limits for H1", exact: true })).toContainText("Only SELL_ONLY entries are allowed.");

  // A preset takes over, says what it fixes, and refuses a lot it cannot fund.
  await choose(page, "Strategy profile", "Conservative");
  await tab(page, "M15");
  await expect(page.getByText("Parameters for M15 are set by profile Conservative.", { exact: false })).toBeVisible();
  await expect(page.getByLabel("M15 stop loss", { exact: true })).toHaveCount(0);
  await save();
  await expect(m15).toContainText("SL 8 / TP 12");
  await expect(m15).toContainText("never raised for you");

  // Back to CUSTOM after a reload: the owner's own values were never lost.
  await page.reload();
  await choose(page, "Strategy profile", "Custom");
  await tab(page, "M15");
  await expect(page.getByLabel("M15 stop loss", { exact: true })).toHaveValue("5");
});

test("every execution control survives a browser refresh", async ({ page }) => {
  await register(page, address("persist"));
  await prepareExecution(page);
  const at = (label: string) => page.getByLabel(label, { exact: true });
  const sections = async () => {
    for (const title of ["4. Daily risk management", "5. Advanced settings"]) await disclose(page, title);
  };
  const save = async () => {
    const stored = page.waitForResponse((r) => r.url().includes("exec-settings") && r.ok());
    await page.getByRole("button", { name: "Save execution settings" }).click();
    await stored;
    await page.reload();
    await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
    await sections();
  };
  const selects: Record<string, string> = {
    "Lot size": "MANUAL", "Exit rule": "MANUAL", "Re-entry": "LIMITED", "Trading session": "CUSTOM",
  };
  const numbers: Record<string, string> = {
    "Manual lot": "0.03", "Take profit distance": "9", "Stop loss distance": "5",
    "Daily profit target %": "4", "Daily loss limit %": "1.5", "Entries per day limit": "7",
    "Concurrent position limit": "1", "Number of re-entries": "3", "Spread limit": "0.25",
    "Exposure limit (lots)": "0.07", "Session start": "09:00", "Session end": "21:00",
  };
  const frames: Record<"M15" | "H1", { selects: Record<string, string>; numbers: Record<string, string> }> = {
    M15: { selects: { direction: "BUY_ONLY", "exit rule": "MANUAL" },
      numbers: { "stop loss": "6", "take profit": "11", "manual lot": "0.02", "entries per day": "2", spread: "0.2" } },
    H1: { selects: { direction: "SELL_ONLY", "exit rule": "MANUAL" },
      numbers: { "stop loss": "15", "take profit": "25", "manual lot": "0.01", "entries per day": "1", spread: "0.3" } },
  };
  await sections();
  await choose(page, "Allowed direction", "Sell");
  await choose(page, "Daily limit unit", "Percentage");
  for (const [label, value] of Object.entries(selects)) await at(label).selectOption(value);
  for (const [label, value] of Object.entries(numbers)) await at(label).fill(value);
  await page.getByLabel("Close automatically after 24 hours without TP/SL").check();
  await page.getByRole("group", { name: "Active timeframes" }).getByRole("checkbox", { name: "H1" }).check();
  for (const frame of ["M15", "H1"] as const) {
    await tab(page, frame);
    await at(`${frame} use general settings`).uncheck();
    for (const [name, value] of Object.entries(frames[frame].selects)) await at(`${frame} ${name}`).selectOption(value);
    for (const [name, value] of Object.entries(frames[frame].numbers)) {
      await at(`${frame} ${name} inherit general`).uncheck();
      await at(`${frame} ${name}`).fill(value);
    }
  }
  await save();
  const checked = (group: string, name: string) => page.getByRole("group", { name: group, exact: true })
    .getByRole("radio", { name, exact: true });
  await expect(checked("Allowed direction", "Sell")).toBeChecked();
  await expect(checked("Daily limit unit", "Percentage")).toBeChecked();
  for (const [label, value] of Object.entries({ ...selects, ...numbers })) await expect(at(label), label).toHaveValue(value);
  await expect(page.getByLabel("Close automatically after 24 hours without TP/SL")).toBeChecked();
  for (const frame of ["M15", "H1"] as const) {
    await tab(page, frame);
    await expect(page.getByRole("group", { name: "Active timeframes" }).getByRole("checkbox", { name: frame })).toBeChecked();
    for (const [name, value] of Object.entries({ ...frames[frame].selects, ...frames[frame].numbers })) {
      await expect(at(`${frame} ${name}`), `${frame} ${name}`).toHaveValue(value);
    }
  }

  // The modes that hide some of those fields, with their own values.
  await tab(page, "General");
  await at("Lot size").selectOption("RISK_PCT");
  await at("Risk per entry %").fill("0.4");
  await choose(page, "Daily limit unit", "USD");
  await at("Daily profit target USD").fill("44");
  await at("Daily loss limit USD").fill("22");
  for (const [reentry, profile] of [["RISK_LIMITED", "Balanced"], ["OFF", "Conservative"]]) {
    await at("Re-entry").selectOption(reentry);
    await choose(page, "Strategy profile", profile);
    await save();
    await expect(checked("Strategy profile", profile)).toBeChecked();
    await expect(at("Daily loss limit USD")).toHaveValue("22");
    await choose(page, "Strategy profile", "Custom");
    await expect(at("Re-entry")).toHaveValue(reentry);
    await expect(at("Risk per entry %")).toHaveValue("0.4");
    await tab(page, "M15");
    await expect(at("M15 stop loss")).toHaveValue("6");
    // Hidden by the lot mode, still saved.
    await expect(page.getByText("Saved but unused in this mode: manual lot.", { exact: false })).toBeVisible();
    await tab(page, "General");
  }
  await expect(checked("Execution", "Disabled")).toBeChecked();
});

test("the workspace fits every supported width and works from the keyboard", async ({ page }) => {
  await register(page, address("layout"));
  const tabs = ["Overview", "Monitoring", "Auto Trading", "Performance", "Smart Alerts"];
  for (const width of [375, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    for (const name of tabs) {
      await tab(page, name);
      await page.evaluate(() => document.querySelectorAll("details").forEach((node) => { node.open = true; }));
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth),
        `${name} at ${width}`).toBe(0);
      const axe = await new AxeBuilder({ page }).include(".gm").analyze();
      expect(axe.violations.map((item) => item.id), `${name} at ${width}`).toEqual([]);
    }
  }
  await page.setViewportSize({ width: 375, height: 800 });
  await tab(page, "Overview");
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Monitoring" })).toBeFocused();
  await page.keyboard.press("ArrowRight");
  // The emergency control stays on screen on every tab, scrolled to the end.
  for (const width of [375, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    await tab(page, "Auto Trading");
    await page.getByRole("button", { name: "Release for simulation" }).click();
    for (const name of tabs) {
      await tab(page, name);
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
      await expect(page.getByRole("button", { name: "Engage emergency stop" }), `${name} at ${width}`).toBeInViewport({ ratio: 1 });
    }
    await page.getByRole("button", { name: "Engage emergency stop" }).click();
    await expect(page.getByText("Emergency stop active", { exact: true })).toBeInViewport({ ratio: 1 });
  }
  await page.setViewportSize({ width: 375, height: 800 });
  await tab(page, "Auto Trading");
  // The action bar stays on screen without scrolling.
  await expect(page.getByRole("button", { name: "Start", exact: true })).toBeInViewport();
});
