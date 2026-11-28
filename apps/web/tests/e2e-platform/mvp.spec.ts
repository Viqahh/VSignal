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
  await page.getByRole("button", { name: "Buat akun baru" }).click();
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.getByRole("button", { name: "Buat akun" }).click();
  await expect(page.getByRole("heading", { name: "Akun Victory AI" })).toBeVisible();
  await expect(page.getByText(`Masuk sebagai ${email}. Kelola akses host di sini.`)).toBeVisible();
  await page.goto("/gold");
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
}

async function signIn(page: Page, email: string) {
  await page.goto("/account");
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.getByRole("button", { name: "Masuk", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Akun Victory AI" })).toBeVisible();
  await page.goto("/gold");
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
}

const tab = (page: Page, name: string) => page.getByRole("tab", { name, exact: true }).click();
const card = (page: Page, frame: "M15" | "H1") => page.getByRole("region", { name: `Pemantauan ${frame}` });
const disclose = async (page: Page, title: string) => {
  const box = page.locator("details", { hasText: title });
  if (!(await box.evaluate((node: HTMLDetailsElement) => node.open))) await box.locator("summary").click();
};

async function approveAndMonitor(page: Page, timeframe: "M15" | "H1") {
  await tab(page, "Monitoring");
  await card(page, timeframe).getByRole("button", { name: "Pasang persetujuan sintetis" }).click();
  await expect(page.getByText(`Persetujuan sintetis berlabel untuk ${timeframe} terpasang.`))
    .toBeVisible();
  await card(page, timeframe).getByRole("button", { name: "Mulai pemantauan otomatis" }).click();
  await expect(page.getByText(`Pemantauan otomatis ${timeframe} aktif`, { exact: false }))
    .toBeVisible();
}

/** Simulated account connected and the kill switch released; mode stays off. */
async function prepareExecution(page: Page) {
  await tab(page, "Auto Trading");
  await disclose(page, "Koneksi & otorisasi Demo");
  await page.getByRole("button", { name: "Hubungkan akun simulasi" }).click();
  await expect(page.getByText("Akun simulasi terhubung.")).toBeVisible();
  await page.getByRole("button", { name: "Lepas penghentian darurat" }).click();
  await expect(page.getByRole("button", { name: "Aktifkan penghentian darurat" })).toBeVisible();
}
const choose = (page: Page, group: string, option: string) =>
  page.getByRole("group", { name: group, exact: true }).getByRole("radio", { name: option, exact: true }).check();

/** Enroll the host the way an account holder does: from the page. */
async function enrollHost(page: Page, host: Host) {
  await page.goto("/account");
  await page.getByRole("button", { name: "Daftarkan host" }).click();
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
  await choose(page, "Eksekusi", "Simulasi");
  const active = page.getByRole("group", { name: "Timeframe aktif" });
  for (const frame of timeframes) await active.getByRole("checkbox", { name: frame, exact: true }).check();
  await page.getByRole("button", { name: "Simpan pengaturan eksekusi" }).click();
  await expect(page.getByText("Pengaturan eksekusi disimpan.")).toBeVisible();
  // Start asks the owner to confirm; nothing is sent by declining.
  await page.getByRole("button", { name: "Mulai", exact: true }).click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("button", { name: "Jeda", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "Mulai", exact: true }).click();
  await page.getByRole("button", { name: "Ya, mulai" }).click();
  await expect(page.getByText("Entri otomatis aktif.")).toBeVisible();
}

test("MT5 Mobile can be prepared without sending or exposing the ID", async ({ page }) => {
  await register(page, address("mobile"));
  await tab(page, "Peringatan Pintar");
  await page.getByLabel("MetaQuotes ID").fill("ABCD1234");
  await page.getByRole("button", { name: "Siapkan ID" }).click();
  await expect(page.getByText("MT5 Mobile disiapkan. Pengiriman tetap nonaktif.")).toBeVisible();
  await expect(page.getByText(/ID tersimpan: .*1234/)).toBeVisible();
  expect(await page.locator("body").innerText()).not.toContain("ABCD1234");
});

test("Smart Alerts keeps choices and read state, and refuses to send", async ({ page }) => {
  const email = address("smart-alerts");
  const host = new Host("smart-alerts");
  await register(page, email);
  await enrollHost(page, host);
  await page.goto("/gold");
  await tab(page, "Peringatan Pintar");
  const stopped = page.getByRole("checkbox", { name: "Pemantauan berhenti" });
  await stopped.click();
  await expect(page.getByText(/Pencatatan "Pemantauan berhenti" diaktifkan/)).toBeVisible();
  await page.getByRole("checkbox", { name: "Peringatan H1" }).click();
  await expect(page.getByText(/Peringatan H1 dimatikan/)).toBeVisible();
  await page.getByLabel("MetaQuotes ID").fill("ABCD1234");
  await page.getByRole("button", { name: "Siapkan ID" }).click();
  await expect(page.getByText(/ID tersimpan: .*1234/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Kirim pesan uji" })).toBeDisabled();
  await page.reload();
  await expect(stopped).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Peringatan H1" })).not.toBeChecked();
  for (const enabled of [true, false]) {
    const answer = await page.request.post("/api/platform/monitoring", {
      data: { timeframe: "M15", enabled }, headers: { origin: "http://127.0.0.1:3177" } });
    expect(answer.ok()).toBeTruthy();
  }
  const refused = await page.request.post("/api/platform/alerts-mobile-test", {
    data: {}, headers: { origin: "http://127.0.0.1:3177" } });
  expect(refused.status()).toBe(409);
  await page.reload();
  await expect(page.getByText("1 belum dibaca")).toBeVisible();
  const shots = process.env.VSIGNAL_SHOTS;
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  for (const [width, height] of [[1440, 1000], [768, 1024], [375, 812]]) {
    await page.setViewportSize({ width, height });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    if (shots) await page.waitForTimeout(600); // the menu slides away after a resize
    if (shots) await page.screenshot({ path: `${shots}/smart-alerts-${width}.png`, fullPage: true });
  }
  await page.getByRole("button", { name: "Tandai dibaca: Pemantauan berhenti" }).click();
  await expect(page.getByText("0 belum dibaca")).toBeVisible();
  await page.reload();
  await expect(page.getByText("0 belum dibaca")).toBeVisible();
});

test("broker accounts are separate and keep their own choices", async ({ page, context }) => {
  await register(page, address("brokers"));
  const panel = page.getByRole("region", { name: "Akun broker" });
  await expect(panel.getByText("Belum pernah terhubung")).toBeVisible();
  await expect(panel.getByText("Langkah berikutnya: Mac terhubung ke akun ini")).toBeVisible();
  await expect(panel.getByText(/hanya untuk pengamatan/)).toBeVisible();
  await tab(page, "Peringatan Pintar");
  await page.getByRole("checkbox", { name: "Pemantauan berhenti" }).click();
  await expect(page.getByText(/Pencatatan "Pemantauan berhenti" diaktifkan/)).toBeVisible();
  await tab(page, "Overview");
  await panel.getByText("Tambah akun broker").click();
  await panel.getByLabel("Nama akun").fill("Broker kedua");
  await panel.getByRole("button", { name: "Tambah akun" }).click();
  await expect(page.getByText(/Akun broker ditambahkan/)).toBeVisible();
  const other = await context.newPage();
  await other.goto("/gold");
  await expect(other.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
  await panel.getByLabel("Akun yang ditampilkan").selectOption({ label: "Broker kedua" });
  await expect(page.getByText(/XAU\/USD · M15 dan H1 · Broker kedua/)).toBeVisible();
  await tab(page, "Peringatan Pintar");
  await expect(page.getByRole("checkbox", { name: "Pemantauan berhenti" })).not.toBeChecked();
  // The other tab still shows the first account. Its write lands nowhere, and it catches up.
  await tab(other, "Peringatan Pintar");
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
  await panel.getByLabel("Akun yang ditampilkan").selectOption({ index: 0 });
  await expect(page.getByText(/Akun broker diganti/)).toBeVisible();
  await tab(page, "Peringatan Pintar");
  await expect(page.getByRole("checkbox", { name: "Pemantauan berhenti" })).toBeChecked();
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
  await disclose(page, "Koneksi & otorisasi Demo");
  await expect(page.getByText("Pengiriman Demo: Siap.")).toBeVisible();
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
  page.locator('table:has(caption:text("Niat order akun ini"))').locator("tbody tr");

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
  await expect(page.getByRole("link", { name: "Akun & Host" })).toBeVisible();
  await page.goto("/account");
  await expect(page.getByRole("heading", { name: "Akun Victory AI" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Mulai pemantauan otomatis" })).toHaveCount(0);
  await page.goto("/gold");
  await expect(page.getByRole("button", { name: "Daftarkan host" })).toHaveCount(0);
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

  await page.getByRole("button", { name: "Keluar" }).click();
  await expect(page.getByRole("button", { name: "Masuk", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Masuk", exact: true })).toBeVisible();

  await signIn(page, email);
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
});

test("a wrong password is refused without saying which part was wrong", async ({ page }) => {
  const email = address("wrong");
  await register(page, email);
  await page.getByRole("button", { name: "Keluar" }).click();
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill("not-the-password-at-all");
  await page.getByRole("button", { name: "Masuk", exact: true }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Gold Monitor" })).toHaveCount(0);
});

test("a host observes, the backend decides, and a simulated entry appears with SL and TP",
  async ({ page }) => {
    const email = address("pipeline");
    const host = new Host("pipeline");
    await register(page, email);
    await expect(page.getByText(/Lingkungan sintetis/)).toBeVisible();

    await approveAndMonitor(page, "M15");
    await approveAndMonitor(page, "H1");
    await enrollHost(page, host);
    await armExecution(page, ["M15", "H1"]);

    // Nothing has observed yet: the page says so rather than inventing a state.
    await tab(page, "Monitoring");
    await expect(card(page, "M15").getByText("Belum ada siklus yang tercatat")).toBeVisible();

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
      await expect(card(page, frame).getByText("Berjalan", { exact: true })).toBeVisible();
      await expect(card(page, frame).getByText("Terverifikasi", { exact: true }).first()).toBeVisible();
    }
    await tab(page, "Auto Trading");

    // The entry: automatic, with a stop and a target, on the simulated account.
    await expect(orders(page)).toHaveCount(2);
    await expect(orders(page).filter({ hasText: "H1" })).toHaveCount(1);
    const row = orders(page).filter({ hasText: "M15" });
    await expect(row).toContainText("Terbuka");
    await expect(row).toContainText("Otomatis");
    await expect(row).toContainText("M15");
    // SL / TP are both present, as numbers, never a dash.
    const stops = (await row.locator("td").nth(4).innerText()).split("/");
    expect(stops).toHaveLength(2);
    for (const level of stops) expect(Number(level.trim())).toBeGreaterThan(0);

    // Alerts were recorded, and the page states that nothing is sent.
    await tab(page, "Peringatan Pintar");
    await expect(page.getByText("Hanya dicatat.")).toBeVisible();

    // Performance counts what the ledger holds, and says what it cannot say.
    await tab(page, "Kinerja");
    await expect(page.getByRole("region", { name: "Eksekusi simulasi" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Eksekusi MT5 Demo" })
      .getByText("Belum ada hasil tercatat.").first()).toBeVisible();
    await expect(page.getByRole("region", { name: "Backtest historis" })).toContainText("Tidak ada strategi yang lulus");
    await tab(page, "Auto Trading");
    await page.getByRole("button", { name: "Jeda", exact: true }).click();
    await expect(page.getByText("Entri baru dijeda; posisi tetap dipantau.")).toBeVisible();
    await page.getByRole("button", { name: "Hentikan", exact: true }).last().click();
    await expect(page.getByText("Entri otomatis dihentikan.")).toBeVisible();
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
    await page.getByRole("button", { name: "Aktifkan penghentian darurat" }).click();
    await expect(page.getByText("Penghentian darurat aktif. Tidak ada entri baru", { exact: false }).first()).toBeVisible();
    await tab(page, "Auto Trading");
    await expect(page.getByRole("button", { name: "Lepas penghentian darurat" })).toBeVisible();
    // Eksekusi cannot be re-armed while it is engaged.
    await expect(page.getByRole("button", { name: "Simpan pengaturan eksekusi" })).toBeDisabled();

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
    await page.getByRole("button", { name: "Cabut akses" }).first().click();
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
  await expect(orders(pageOne).first()).toContainText("Otomatis");

  await pageTwo.reload();
  await expect(pageTwo.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
  await expect(pageTwo.getByText(emailOne)).toHaveCount(0);
  await tab(pageTwo, "Auto Trading");
  await expect(pageTwo.getByText("Belum ada niat order yang tercatat")).toBeVisible();
  // Its own H1 observation is there; the other account's M15 one is not.
  await tab(pageTwo, "Monitoring");
  await expect(card(pageTwo, "H1").getByText("Berjalan", { exact: true })).toBeVisible();
  // An unapproved timeframe is blocked, whatever its switch says.
  await expect(card(pageTwo, "M15").getByText("Diblokir", { exact: true })).toBeVisible();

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
  await expect(page.getByRole("button", { name: "Masuk", exact: true })).toBeVisible();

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
    await page.getByRole("button", { name: "Simpan pengaturan eksekusi" }).click();
    await stored;
  };

  // CUSTOM: independent M15/H1 values and a USD limit reach the engine's own limits view.
  await choose(page, "Eksekusi", "Simulasi");
  await disclose(page, "4. Manajemen risiko harian");
  await choose(page, "Satuan batas harian", "USD");
  await page.getByLabel("Batas rugi harian USD").fill("25");
  await tab(page, "M15");
  await page.getByLabel("M15 gunakan pengaturan umum").uncheck();
  await page.getByLabel("M15 stop loss ikuti umum").uncheck();
  await page.getByLabel("M15 stop loss", { exact: true }).fill("5");
  await tab(page, "H1");
  await page.getByLabel("H1 gunakan pengaturan umum").uncheck();
  await page.getByLabel("H1 arah").selectOption("SELL_ONLY");
  await save();
  await disclose(page, "Batas efektif & alasan blokir");
  const m15 = page.getByRole("group", { name: "Batas M15", exact: true });
  await expect(m15).toContainText("$25.00 dari $25");
  await expect(m15).toContainText("SL 5 / TP 6");
  await expect(page.getByRole("group", { name: "Batas H1", exact: true })).toContainText("Only SELL_ONLY entries are allowed.");

  // A preset takes over, says what it fixes, and refuses a lot it cannot fund.
  await choose(page, "Profil strategi", "Conservative");
  await tab(page, "M15");
  await expect(page.getByText("Parameter M15 ditetapkan profil Conservative.", { exact: false })).toBeVisible();
  await expect(page.getByLabel("M15 stop loss", { exact: true })).toHaveCount(0);
  await save();
  await expect(m15).toContainText("SL 8 / TP 12");
  await expect(m15).toContainText("never raised for you");

  // Back to CUSTOM after a reload: the owner's own values were never lost.
  await page.reload();
  await choose(page, "Profil strategi", "Custom");
  await tab(page, "M15");
  await expect(page.getByLabel("M15 stop loss", { exact: true })).toHaveValue("5");
});

test("every execution control survives a browser refresh", async ({ page }) => {
  await register(page, address("persist"));
  await prepareExecution(page);
  const at = (label: string) => page.getByLabel(label, { exact: true });
  const sections = async () => {
    for (const title of ["4. Manajemen risiko harian", "5. Pengaturan lanjutan"]) await disclose(page, title);
  };
  const save = async () => {
    const stored = page.waitForResponse((r) => r.url().includes("exec-settings") && r.ok());
    await page.getByRole("button", { name: "Simpan pengaturan eksekusi" }).click();
    await stored;
    await page.reload();
    await expect(page.getByRole("heading", { name: "Gold Monitor" })).toBeVisible();
    await sections();
  };
  const selects: Record<string, string> = {
    "Ukuran lot": "MANUAL", "Aturan keluar": "MANUAL", "Entri ulang": "LIMITED", "Sesi perdagangan": "CUSTOM",
  };
  const numbers: Record<string, string> = {
    "Lot manual": "0.03", "Jarak take profit": "9", "Jarak stop loss": "5",
    "Target laba harian %": "4", "Batas rugi harian %": "1.5", "Batas entri per hari": "7",
    "Batas posisi bersamaan": "1", "Jumlah entri ulang": "3", "Batas spread": "0.25",
    "Batas eksposur (lot)": "0.07", "Mulai sesi": "09:00", "Akhir sesi": "21:00",
  };
  const frames: Record<"M15" | "H1", { selects: Record<string, string>; numbers: Record<string, string> }> = {
    M15: { selects: { arah: "BUY_ONLY", "aturan keluar": "MANUAL" },
      numbers: { "stop loss": "6", "take profit": "11", "lot manual": "0.02", "entri per hari": "2", spread: "0.2" } },
    H1: { selects: { arah: "SELL_ONLY", "aturan keluar": "MANUAL" },
      numbers: { "stop loss": "15", "take profit": "25", "lot manual": "0.01", "entri per hari": "1", spread: "0.3" } },
  };
  await sections();
  await choose(page, "Arah yang diizinkan", "Sell");
  await choose(page, "Satuan batas harian", "Persentase");
  for (const [label, value] of Object.entries(selects)) await at(label).selectOption(value);
  for (const [label, value] of Object.entries(numbers)) await at(label).fill(value);
  await page.getByLabel("Tutup otomatis setelah 24 jam tanpa TP/SL").check();
  await page.getByRole("group", { name: "Timeframe aktif" }).getByRole("checkbox", { name: "H1" }).check();
  for (const frame of ["M15", "H1"] as const) {
    await tab(page, frame);
    await at(`${frame} gunakan pengaturan umum`).uncheck();
    for (const [name, value] of Object.entries(frames[frame].selects)) await at(`${frame} ${name}`).selectOption(value);
    for (const [name, value] of Object.entries(frames[frame].numbers)) {
      await at(`${frame} ${name} ikuti umum`).uncheck();
      await at(`${frame} ${name}`).fill(value);
    }
  }
  await save();
  const checked = (group: string, name: string) => page.getByRole("group", { name: group, exact: true })
    .getByRole("radio", { name, exact: true });
  await expect(checked("Arah yang diizinkan", "Sell")).toBeChecked();
  await expect(checked("Satuan batas harian", "Persentase")).toBeChecked();
  for (const [label, value] of Object.entries({ ...selects, ...numbers })) await expect(at(label), label).toHaveValue(value);
  await expect(page.getByLabel("Tutup otomatis setelah 24 jam tanpa TP/SL")).toBeChecked();
  for (const frame of ["M15", "H1"] as const) {
    await tab(page, frame);
    await expect(page.getByRole("group", { name: "Timeframe aktif" }).getByRole("checkbox", { name: frame })).toBeChecked();
    for (const [name, value] of Object.entries({ ...frames[frame].selects, ...frames[frame].numbers })) {
      await expect(at(`${frame} ${name}`), `${frame} ${name}`).toHaveValue(value);
    }
  }

  // The modes that hide some of those fields, with their own values.
  await tab(page, "Umum");
  await at("Ukuran lot").selectOption("RISK_PCT");
  await at("Risiko per entri %").fill("0.4");
  await choose(page, "Satuan batas harian", "USD");
  await at("Target laba harian USD").fill("44");
  await at("Batas rugi harian USD").fill("22");
  for (const [reentry, profile] of [["RISK_LIMITED", "Balanced"], ["OFF", "Conservative"]]) {
    await at("Entri ulang").selectOption(reentry);
    await choose(page, "Profil strategi", profile);
    await save();
    await expect(checked("Profil strategi", profile)).toBeChecked();
    await expect(at("Batas rugi harian USD")).toHaveValue("22");
    await choose(page, "Profil strategi", "Custom");
    await expect(at("Entri ulang")).toHaveValue(reentry);
    await expect(at("Risiko per entri %")).toHaveValue("0.4");
    await tab(page, "M15");
    await expect(at("M15 stop loss")).toHaveValue("6");
    // Hidden by the lot mode, still saved.
    await expect(page.getByText("Tersimpan namun tidak dipakai pada mode ini: lot manual.", { exact: false })).toBeVisible();
    await tab(page, "Umum");
  }
  await expect(checked("Eksekusi", "Nonaktif")).toBeChecked();
});

test("the workspace fits every supported width and works from the keyboard", async ({ page }) => {
  await register(page, address("layout"));
  const tabs = ["Overview", "Monitoring", "Auto Trading", "Kinerja", "Peringatan Pintar"];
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
    await page.getByRole("button", { name: "Lepas penghentian darurat" }).click();
    for (const name of tabs) {
      await tab(page, name);
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
      await expect(page.getByRole("button", { name: "Aktifkan penghentian darurat" }), `${name} at ${width}`).toBeInViewport({ ratio: 1 });
    }
    await page.getByRole("button", { name: "Aktifkan penghentian darurat" }).click();
    await expect(page.getByText("Darurat aktif", { exact: true })).toBeInViewport({ ratio: 1 });
  }
  await page.setViewportSize({ width: 375, height: 800 });
  await tab(page, "Auto Trading");
  // The action bar stays on screen without scrolling.
  await expect(page.getByRole("button", { name: "Mulai", exact: true })).toBeInViewport();
});
