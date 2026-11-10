// Private, read-only smoke against the genuine gated A12 engine and web page.
// Keep assertions value-free: a failure must not print restricted evidence.
import { chromium } from "@playwright/test";

const engine = new URL(process.env.PERF_ENGINE_URL ?? "http://127.0.0.1:8126");
const web = new URL(process.env.PERF_WEB_URL ?? "http://127.0.0.1:3156");
class SmokeFailure extends Error {}
const check = (condition, code) => {
  if (!condition) throw new SmokeFailure(code);
};
const percent = (value) => `${(Number(value) * 100).toFixed(1)}%`;

async function run() {
  check(
    [engine, web].every((url) => url.protocol === "http:" && url.hostname === "127.0.0.1" && !url.username && !url.password),
    "loopback-only",
  );
  const browser = await chromium.launch({ headless: true });
  try {
    for (const dimension of ["instrument", "timeframe"]) {
      const endpoint = new URL("/api/v1/performance/historical", engine);
      endpoint.searchParams.set("population", "risk-v0.3/TP1");
      endpoint.searchParams.set("dimension", dimension);
      const result = await fetch(endpoint);
      check(result.status === 200, `${dimension}-backend-status`);
      const evidence = await result.json();
      check(evidence.evidence_class === "HISTORICAL_SIMULATED" && evidence.dimension === dimension, `${dimension}-identity`);
      const row = evidence.breakdowns.find((item) => item.metrics.tp_vs_sl?.value != null && !item.metrics.tp_vs_sl.suppressed && item.metrics.resolution_rate?.value != null && !item.metrics.resolution_rate.suppressed);
      check(row, `${dimension}-published-row`);

      const page = await browser.newPage();
      const browserRequests = [];
      page.on("request", (request) => browserRequests.push(request.url()));
      const view = new URL("/performance", web);
      for (const [key, value] of Object.entries({ evidence: "historical", target: "CRYPTO_TP1", dimension, row: row.key })) view.searchParams.set(key, value);
      const pageResponse = await page.goto(view.href);
      check(pageResponse?.status() === 200, `${dimension}-page-status`);
      await page.getByRole("heading", { name: "Evidence provenance" }).waitFor();
      check(await page.getByRole("heading", { name: "Historical simulated evidence" }).count() === 1, `${dimension}-historical-heading`);
      check(await page.getByRole("heading", { name: "Forward observed evidence" }).count() === 0, `${dimension}-forward-isolation`);
      check(browserRequests.every((url) => new URL(url).origin === web.origin), `${dimension}-browser-boundary`);

      const chart = page.getByTestId("tp-hit-chart");
      const items = chart.locator("ol > li");
      check(await items.count() === evidence.breakdowns.length, `${dimension}-row-count`);
      let selected;
      for (const item of await items.all()) if (await item.getAttribute("data-key") === row.key) selected = item;
      check(selected && await selected.getAttribute("data-selected") === "true", `${dimension}-row-identifier`);
      const rate = row.metrics.tp_vs_sl;
      const resolution = row.metrics.resolution_rate;
      const chartText = await selected.innerText();
      for (const value of [percent(rate.value), `TP ${rate.numerator} / resolved ${rate.denominator}`, `Sample size ${rate.sample_size}`, `Resolution Rate ${percent(resolution.value)}`, `(${resolution.numerator} / ${resolution.denominator})`]) {
        check(chartText.includes(value), `${dimension}-numeric-reconciliation`);
      }
      const width = await selected.getByTestId("tp-hit-bar").evaluate((bar) => bar.style.width);
      check(Math.abs(Number.parseFloat(width) - Number(rate.value) * 100) < 1e-3, `${dimension}-published-bar-position`);
      const tpCard = await page.getByTestId("metric-tp-vs-sl").innerText();
      const resolutionCard = await page.getByTestId("metric-resolution-rate").innerText();
      check(tpCard.includes(percent(rate.value)) && tpCard.includes(`${rate.numerator} / ${rate.denominator}`) && tpCard.includes(`Sample size ${rate.sample_size}`), `${dimension}-tp-card`);
      check(resolutionCard.includes(percent(resolution.value)) && resolutionCard.includes(`${resolution.numerator} / ${resolution.denominator}`) && resolutionCard.includes(`Sample size ${resolution.sample_size}`), `${dimension}-resolution-card`);
      for (const [label, value] of [
        ["Window start", evidence.window.start], ["Window end", evidence.window.end],
        ["Report hash", evidence.provenance.report_hash], ["Report file SHA-256", evidence.provenance.report_file_sha256],
        ["Dataset version", evidence.provenance.dataset_version], ["Aggregation contract", evidence.provenance.aggregation_contract_version],
        ["Outcome policy", evidence.provenance.outcome_policy_version],
      ]) {
        check((await page.getByText(label, { exact: true }).locator("..").locator("dd").textContent())?.trim() === value, `${dimension}-provenance`);
      }
      check((await page.getByTestId("trade-win-rate-status").innerText()) === "N/A — execution and cost evidence not independently validated", `${dimension}-trade-win-rate`);
      await page.close();
      console.log(`PASS ${dimension}: exact backend row, numeric fields, identifiers, window, provenance, browser boundary`);
    }

    const endpoint = new URL("/api/v1/performance/historical", engine);
    endpoint.searchParams.set("population", "risk-v0.3/TP1");
    endpoint.searchParams.set("dimension", "requested_strategy");
    const evidence = await (await fetch(endpoint)).json();
    const missing = evidence.breakdowns.find((item) => item.metrics.tp_vs_sl == null);
    check(missing, "missing-row-available");
    const page = await browser.newPage();
    const view = new URL("/performance", web);
    for (const [key, value] of Object.entries({ target: "CRYPTO_TP1", dimension: "requested_strategy", row: missing.key })) view.searchParams.set(key, value);
    await page.goto(view.href);
    const chart = page.getByTestId("tp-hit-chart");
    await chart.waitFor();
    let missingItem;
    for (const item of await chart.locator("ol > li").all()) if (await item.getAttribute("data-key") === missing.key) missingItem = item;
    check(missingItem && (await missingItem.innerText()).includes("Not published") && await missingItem.getByTestId("tp-hit-bar").count() === 0, "missing-rate-state");
    check((await page.getByTestId("trade-win-rate-status").innerText()) === "N/A — execution and cost evidence not independently validated", "missing-row-trade-win-rate");
    await page.close();
    check((await fetch(new URL("/api/v1/performance/historical", web))).status === 404, "no-public-proxy");
    console.log("PASS real missing value, WR3 N/A, no web analytics proxy");

    const forward = await browser.newPage();
    await forward.goto(new URL("/performance?evidence=forward", web).href);
    await forward.getByTestId("trade-win-rate-status").waitFor();
    check(await forward.getByRole("heading", { name: "Historical simulated evidence" }).count() === 0, "forward-isolation");
    check(await forward.getByTestId("performance-unavailable").count() === 1, "forward-unavailable");
    check(await forward.getByTestId("metric-tp-vs-sl").count() === 0, "forward-no-rate");
    check((await forward.getByTestId("trade-win-rate-status").innerText()) === "N/A — execution and cost evidence not independently validated", "forward-trade-win-rate");
    await forward.close();
    console.log("PASS forward remains separate and Trading Win Rate unavailable");
  } finally {
    await browser.close();
  }
}

run().catch((error) => {
  const location = error instanceof Error ? error.stack?.match(/performance-real-smoke\.mjs:(\d+):(\d+)/)?.[0] : undefined;
  console.error(`FAIL private Performance smoke: ${error instanceof SmokeFailure ? error.message : `browser-or-network-check ${location ?? ""}`}`);
  process.exitCode = 1;
});
