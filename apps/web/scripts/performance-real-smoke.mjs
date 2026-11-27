// Private, read-only smoke against the genuine gated A12 engine and web page.
// Keep assertions value-free: a failure must not print restricted evidence.
import { chromium } from "@playwright/test";
import { chmodSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const engine = new URL(process.env.PERF_ENGINE_URL ?? "http://127.0.0.1:8126");
const web = new URL(process.env.PERF_WEB_URL ?? "http://127.0.0.1:3156");
class SmokeFailure extends Error {}
const check = (condition, code) => {
  if (!condition) throw new SmokeFailure(code);
};
const percent = (value) => `${(Number(value) * 100).toFixed(1)}%`;
const targets = {
  CRYPTO_TP1: "risk-v0.3/TP1",
  CRYPTO_TP2: "risk-v0.3/TP2",
  CRYPTO_TP3: "risk-v0.3/TP3",
  CROSS_ASSET_PRIMARY: "CROSS_ASSET_PRIMARY_TARGET/PRIMARY",
};
const reportFile = "6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c";
const reportCore = "bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973";

async function backend(target, dimension) {
  const endpoint = new URL("/api/v1/performance/historical", engine);
  endpoint.searchParams.set("population", targets[target]);
  endpoint.searchParams.set("dimension", dimension);
  const result = await fetch(endpoint);
  check(result.status === 200, `${target}-${dimension}-backend-status`);
  const evidence = await result.json();
  check(evidence.evidence_class === "HISTORICAL_SIMULATED" && evidence.population === targets[target] && evidence.dimension === dimension, `${target}-${dimension}-identity`);
  check(evidence.provenance.report_file_sha256 === reportFile && evidence.provenance.report_hash === reportCore, `${target}-${dimension}-hashes`);
  check(evidence.window.start === "2022-01-01T00:00:00+00:00" && evidence.window.end === "2025-01-01T00:00:00+00:00", `${target}-${dimension}-window`);
  return evidence;
}

async function reconcile(page, evidence, row) {
  const code = `${evidence.population}-${evidence.dimension}`;
  check(new URL(page.url()).searchParams.get("row") === row.key, `${code}-url-selection`);
  check((await page.getByTestId("historical-breakdown").locator(`tr[data-selected="true"] th[data-key]`).getAttribute("data-key")) === row.key, `${code}-table-selection`);
  check((await page.getByTestId("tp-hit-chart").locator('li[data-selected="true"]').getAttribute("data-key")) === row.key, `${code}-chart-selection`);
  const selectedChart = page.getByTestId("tp-hit-chart").locator('li[data-selected="true"]');
  const chartText = await selectedChart.innerText();
  const selectedTable = await page.getByTestId("historical-breakdown").locator('tr[data-selected="true"]').innerText();
  const tp = row.metrics.tp_vs_sl;
  const resolution = row.metrics.resolution_rate;
  if (tp?.value && resolution?.value) {
    check(chartText.includes(percent(tp.value)) && chartText.includes(`TP ${tp.numerator} / resolved ${tp.denominator}`) && chartText.includes(`Sample size ${tp.sample_size}`) && chartText.includes(`Resolution Rate ${percent(resolution.value)}`), `${code}-chart-values`);
    check(selectedTable.includes(percent(tp.value)) && selectedTable.includes(percent(resolution.value)), `${code}-table-values`);
    const width = await selectedChart.getByTestId("tp-hit-bar").evaluate((bar) => bar.style.width);
    check(Math.abs(Number.parseFloat(width) - Number(tp.value) * 100) < 1e-3, `${code}-chart-position`);
  }
  for (const [name, testId] of [["tp_vs_sl", "metric-tp-vs-sl"], ["resolution_rate", "metric-resolution-rate"], ["signal_coverage", "metric-signal-coverage"]]) {
    const rate = row.metrics[name];
    const card = page.getByTestId(testId);
    const value = await card.innerText();
    if (!rate) check(!value.includes("%"), `${code}-${name}-absent`);
    else {
      check(value.includes(`Sample size ${rate.sample_size}`), `${code}-${name}-sample`);
      if (rate.suppressed) check(!value.includes("%"), `${code}-${name}-suppressed`);
      else check(value.includes(percent(rate.value)) && value.includes(`${rate.numerator} / ${rate.denominator}`), `${code}-${name}-published`);
    }
  }
  for (const [name, count] of Object.entries(row.target_counts ?? {})) {
    const outcome = {tp_hit:"TP_HIT",sl_hit:"SL_HIT",expired:"EXPIRED",ambiguous:"AMBIGUOUS",insufficient_data:"INSUFFICIENT_DATA",open:"OPEN"}[name];
    if (outcome) check((await page.getByTestId("outcome-distribution").locator(`tr[data-outcome="${outcome}"] td`).first().textContent())?.trim() === String(count), `${code}-${name}-count`);
  }
  for (const [name, outcome] of [["expired_rate", "EXPIRED"], ["ambiguous_rate", "AMBIGUOUS"]]) {
    const rate = row.metrics[name];
    if (rate) {
      const text = await page.getByTestId("outcome-distribution").locator(`tr[data-outcome="${outcome}"]`).innerText();
      check(text.includes(`${rate.numerator} / ${rate.denominator}`) && text.includes(`Sample size ${rate.sample_size}`), `${code}-${name}-counts`);
      check(rate.suppressed ? !text.includes("%") : text.includes(percent(rate.value)), `${code}-${name}-rate`);
    }
  }
  const warnings = await page.getByTestId("historical-breakdown").locator('tr[data-selected="true"] [data-warning]').evaluateAll((items) => items.map((item) => item.getAttribute("data-warning")));
  check(JSON.stringify(warnings) === JSON.stringify(row.warnings), `${code}-warnings`);
  check((await page.getByTestId("row-warnings").count()) === (row.warnings.length ? 1 : 0), `${code}-warning-state`);
  await page.getByText("Metode, asal data, dan catatan", { exact: true }).click();
  for (const [label, value] of [["Evidence class", evidence.evidence_class], ["Population", evidence.population], ["Window start", evidence.window.start], ["Window end", evidence.window.end], ["Report hash", evidence.provenance.report_hash], ["Report file SHA-256", evidence.provenance.report_file_sha256], ["Dataset version", evidence.provenance.dataset_version], ["Aggregation contract", evidence.provenance.aggregation_contract_version], ["Outcome policy", evidence.provenance.outcome_policy_version]]) {
    check((await page.getByText(label, { exact: true }).locator("..").locator("dd").textContent())?.trim() === value, `${code}-${label}-provenance`);
  }
  check((await page.getByTestId("trade-win-rate-status").innerText()) === "N/A — execution and cost evidence not independently validated", `${code}-trade-win-rate`);
}

async function run() {
  check(
    [engine, web].every((url) => url.protocol === "http:" && url.hostname === "127.0.0.1" && !url.username && !url.password),
    "loopback-only",
  );
  const browser = await chromium.launch({ headless: true });
  try {
    const privateScreenshots = mkdtempSync(join(tmpdir(), "vsignal-private-performance-"));
    chmodSync(privateScreenshots, 0o700);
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
      await page.getByText("Metode, asal data, dan catatan", { exact: true }).click();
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

    const interactive = await browser.newPage();
    const requests = [];
    interactive.on("request", (request) => requests.push(request.url()));
    await interactive.goto(new URL("/performance?evidence=historical&target=CRYPTO_TP1&dimension=instrument", web).href);
    for (const [target, dimension, selection] of [
      ["CRYPTO_TP1", "instrument", "bar"],
      ["CRYPTO_TP1", "timeframe", "table"],
      ["CRYPTO_TP2", "timeframe", "table"],
      ["CRYPTO_TP3", "instrument", "table"],
      ["CROSS_ASSET_PRIMARY", "instrument", "table"],
    ]) {
      await interactive.locator("#performance-target").selectOption(target);
      await interactive.locator("#performance-dimension").selectOption(dimension);
      await interactive.getByTestId("performance-apply").click();
      const evidence = await backend(target, dimension);
      const row = evidence.breakdowns.find((item) => item.metrics.tp_vs_sl?.value != null && item.metrics.resolution_rate?.value != null);
      check(row, `${target}-${dimension}-eligible-row`);
      const selected = selection === "bar"
        ? interactive.getByTestId("tp-hit-chart").locator(`li[data-key="${row.key}"]`).getByTestId("tp-hit-bar")
        : interactive.getByTestId("historical-breakdown").locator(`th[data-key="${row.key}"] a`);
      await selected.click();
      await reconcile(interactive, evidence, row);
      await interactive.screenshot({ path: join(privateScreenshots, `${target}-${dimension}.png`), fullPage: true });
      console.log(`PASS ${target} ${dimension}: browser selection, backend-to-UI rates, samples, counts, warnings, provenance`);
    }
    for (const width of [375, 768, 1024, 1440]) {
      await interactive.setViewportSize({ width, height: 900 });
      await interactive.evaluate(() => document.fonts.ready);
      const overflow = await interactive.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      check(overflow <= 1, `responsive-${width}`);
      if (width === 375 || width === 1440) await interactive.screenshot({ path: join(privateScreenshots, `responsive-${width}.png`), fullPage: true });
    }
    for (const target of Object.keys(targets)) {
      for (const dimension of ["asset_class", "instrument", "timeframe", "trading_style", "requested_strategy", "selected_strategy", "direction", "year"]) {
        const evidence = await backend(target, dimension);
        const view = new URL("/performance", web);
        for (const [key, value] of Object.entries({ evidence: "historical", target, dimension })) view.searchParams.set(key, value);
        const response = await interactive.goto(view.href);
        check(response?.status() === 200, `${target}-${dimension}-page`);
        check(await interactive.getByTestId("tp-hit-chart").locator("ol > li").count() === evidence.breakdowns.length, `${target}-${dimension}-published-rows`);
        check(await interactive.locator("#performance-target").inputValue() === target && await interactive.locator("#performance-dimension").inputValue() === dimension, `${target}-${dimension}-controls`);
      }
    }
    check(requests.every((url) => new URL(url).origin === web.origin), "interactive-browser-boundary");
    await interactive.close();
    console.log("PASS all 32 population/dimension views, responsive 375/768/1024/1440, browser same-origin; screenshots private");
  } finally {
    await browser.close();
  }
}

run().catch((error) => {
  const location = error instanceof Error ? error.stack?.match(/performance-real-smoke\.mjs:(\d+):(\d+)/)?.[0] : undefined;
  console.error(`FAIL private Performance smoke: ${error instanceof SmokeFailure ? error.message : `browser-or-network-check ${location ?? ""}`}`);
  process.exitCode = 1;
});
