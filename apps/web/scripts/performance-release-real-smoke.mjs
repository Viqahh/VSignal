// Private browser-to-A12 reconciliation. Never print response values or screenshot paths.
import { chromium } from "@playwright/test";
import { createHash } from "node:crypto";
import { chmodSync, mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const engine = new URL(process.env.PERF_ENGINE_URL ?? "http://127.0.0.1:8137");
const web = new URL(process.env.PERF_WEB_URL ?? "http://127.0.0.1:3178");
const targets = {
  CRYPTO_TP1: "risk-v0.3/TP1", CRYPTO_TP2: "risk-v0.3/TP2",
  CRYPTO_TP3: "risk-v0.3/TP3", CROSS_ASSET_PRIMARY: "CROSS_ASSET_PRIMARY_TARGET/PRIMARY",
};
const fileHash = "6c362468c130a0d4201b9fc8717b5b5f1b07e531131e795ef9ef5c091d912a8c";
const coreHash = "bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973";
const check = (value, name) => { if (!value) throw Error(name); };
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const canonical = (value) => JSON.stringify(value, (_, item) => item && typeof item === "object" && !Array.isArray(item)
  ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b))) : item);
const percent = (value) => `${(Number(value) * 100).toFixed(1)}%`;

async function backend(target, dimension) {
  const url = new URL("/api/v1/performance/historical", engine);
  url.searchParams.set("population", targets[target]);
  url.searchParams.set("dimension", dimension);
  const response = await fetch(url);
  check(response.status === 200, "backend-status");
  const evidence = await response.json();
  check(evidence.evidence_class === "HISTORICAL_SIMULATED" && evidence.population === targets[target] && evidence.dimension === dimension, "backend-identity");
  check(evidence.provenance.report_file_sha256 === fileHash && evidence.provenance.report_hash === coreHash, "source-hashes");
  check(evidence.window.start === "2022-01-01T00:00:00+00:00" && evidence.window.end === "2025-01-01T00:00:00+00:00", "source-window");
  return evidence;
}

async function reconcile(page, evidence, row) {
  check(new URL(page.url()).searchParams.get("row") === row.key, "url-row");
  const chart = page.getByTestId("tp-hit-chart").locator('li[data-selected="true"]');
  const table = page.getByTestId("historical-breakdown").locator('tr[data-selected="true"]');
  check(await chart.getAttribute("data-key") === row.key && await table.locator("th[data-key]").getAttribute("data-key") === row.key, "selected-identity");
  for (const [name, testId] of [["tp_vs_sl", "metric-tp-vs-sl"], ["resolution_rate", "metric-resolution-rate"], ["signal_coverage", "metric-signal-coverage"]]) {
    const rate = row.metrics[name];
    const text = await page.getByTestId(testId).innerText();
    if (!rate) check(!text.includes("%"), `${name}-absent`);
    else {
      check(text.includes(`Sample size ${rate.sample_size}`), `${name}-sample`);
      check(rate.suppressed ? !text.includes("%") : text.includes(percent(rate.value)) && text.includes(`${rate.numerator} / ${rate.denominator}`), `${name}-rate`);
    }
  }
  const chartText = await chart.innerText();
  check(chartText.includes(percent(row.metrics.tp_vs_sl.value)) && chartText.includes(`TP ${row.metrics.tp_vs_sl.numerator} / resolved ${row.metrics.tp_vs_sl.denominator}`), "chart-rate");
  check((await table.innerText()).includes(percent(row.metrics.resolution_rate.value)), "table-rate");
  const width = await chart.getByTestId("tp-hit-bar").evaluate((bar) => bar.style.width);
  check(Math.abs(Number.parseFloat(width) - Number(row.metrics.tp_vs_sl.value) * 100) < 1e-3, "chart-position");
  for (const [name, outcome] of [["tp_hit", "TP_HIT"], ["sl_hit", "SL_HIT"], ["expired", "EXPIRED"], ["ambiguous", "AMBIGUOUS"], ["insufficient_data", "INSUFFICIENT_DATA"], ["open", "OPEN"]]) {
    check((await page.getByTestId("outcome-distribution").locator(`tr[data-outcome="${outcome}"] td`).first().textContent())?.trim() === String(row.target_counts[name]), `${name}-count`);
  }
  for (const [name, outcome] of [["expired_rate", "EXPIRED"], ["ambiguous_rate", "AMBIGUOUS"]]) {
    const rate = row.metrics[name];
    const text = await page.getByTestId("outcome-distribution").locator(`tr[data-outcome="${outcome}"]`).innerText();
    check(text.includes(`${rate.numerator} / ${rate.denominator}`) && text.includes(`Sample size ${rate.sample_size}`), `${name}-sample`);
    check(rate.suppressed ? !text.includes("%") : text.includes(percent(rate.value)), `${name}-rate`);
  }
  const warnings = await table.locator("[data-warning]").evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-warning")));
  check(JSON.stringify(warnings) === JSON.stringify(row.warnings), "row-warnings");
  for (const [label, value] of [["Evidence class", evidence.evidence_class], ["Population", evidence.population], ["Window start", evidence.window.start], ["Window end", evidence.window.end], ["Report hash", evidence.provenance.report_hash], ["Report file SHA-256", evidence.provenance.report_file_sha256], ["Dataset version", evidence.provenance.dataset_version], ["Aggregation contract", evidence.provenance.aggregation_contract_version], ["Outcome policy", evidence.provenance.outcome_policy_version]]) {
    check((await page.getByText(label, { exact: true }).locator("..").locator("dd").textContent())?.trim() === value, "provenance");
  }
  check((await page.getByTestId("trade-win-rate-status").innerText()) === "N/A — execution and cost evidence not independently validated", "trade-win-rate");
}

async function run() {
  check([engine, web].every((url) => url.protocol === "http:" && url.hostname === "127.0.0.1"), "loopback-only");
  const bytes = readFileSync(process.env.PERF_ARTIFACT_PATH);
  const manifest = JSON.parse(readFileSync(process.env.PERF_MANIFEST_PATH, "utf8"));
  const artifact = JSON.parse(bytes.toString("utf8"));
  check(manifest.status === "ENGINEERING_PREVIEW" && manifest.artifact_sha256 === hash(bytes) && manifest.source_file_sha256 === fileHash && manifest.source_core_sha256 === coreHash, "artifact-hash");
  check(artifact.schema_version === "a13c-historical-interactive-v2" && artifact.slices.length === 8, "artifact-version");
  check(canonical(manifest.cells) === canonical(artifact.slices.flatMap((slice) => slice.breakdowns.map((row) => ({ population: slice.population, dimension: slice.dimension, key: row.key })))), "cell-allowlist");
  const screenshots = mkdtempSync(join(tmpdir(), "vsignal-private-release-"));
  chmodSync(screenshots, 0o700);
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    const requests = [];
    page.on("request", (request) => requests.push(request.url()));
    await page.goto(new URL("/performance", web).href);
    for (const [target, dimension, via] of [
      ["CRYPTO_TP1", "instrument", "bar"], ["CRYPTO_TP1", "timeframe", "table"],
      ["CRYPTO_TP2", "instrument", "table"], ["CRYPTO_TP3", "timeframe", "table"],
      ["CROSS_ASSET_PRIMARY", "instrument", "table"],
    ]) {
      await page.locator("#performance-target").selectOption(target);
      await page.locator("#performance-dimension").selectOption(dimension);
      await page.getByTestId("performance-apply").click();
      const evidence = await backend(target, dimension);
      const stored = artifact.slices.find((slice) => slice.population === targets[target] && slice.dimension === dimension);
      check(stored && stored.breakdowns.length === evidence.breakdowns.length, "artifact-row-count");
      for (const [index, published] of evidence.breakdowns.entries()) {
        const projected = stored.breakdowns[index];
        check(projected.key === published.key && canonical(projected.metrics) === canonical(Object.fromEntries(Object.entries(published.metrics).filter(([, value]) => value !== null))) && canonical(projected.target_counts) === canonical(published.target_counts) && canonical(projected.warnings) === canonical(published.warnings), "artifact-row-values");
      }
      const row = evidence.breakdowns.find((item) => item.metrics.tp_vs_sl?.value && item.metrics.resolution_rate?.value);
      check(row, "eligible-row");
      const selector = via === "bar" ? page.getByTestId("tp-hit-chart").locator(`li[data-key="${row.key}"]`).getByTestId("tp-hit-bar")
        : page.getByTestId("historical-breakdown").locator(`th[data-key="${row.key}"] a`);
      await selector.click();
      await reconcile(page, evidence, row);
      await page.screenshot({ path: join(screenshots, `${target}-${dimension}.png`), fullPage: true });
      console.log(`PASS ${target} ${dimension}: exact A12 selected row and presentation`);
    }
    for (const target of Object.keys(targets)) for (const dimension of ["instrument", "timeframe"]) {
      const evidence = await backend(target, dimension);
      const view = new URL("/performance", web);
      for (const [key, value] of Object.entries({ evidence: "historical", target, dimension })) view.searchParams.set(key, value);
      check((await page.goto(view.href))?.status() === 200, "preview-status");
      check(await page.getByTestId("tp-hit-chart").locator("ol > li").count() === evidence.breakdowns.length, "preview-rows");
    }
    for (const width of [375, 768, 1024, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.evaluate(() => document.fonts.ready);
      check(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth) <= 1, "responsive");
      if (width === 375 || width === 1440) await page.screenshot({ path: join(screenshots, `responsive-${width}.png`), fullPage: true });
    }
    await page.goto(new URL("/performance?evidence=forward", web).href);
    check(await page.getByTestId("performance-unavailable").count() === 1 && await page.getByTestId("metric-tp-vs-sl").count() === 0, "forward-unavailable");
    await page.goto(new URL("/performance?dimension=year", web).href);
    check(await page.getByTestId("performance-unavailable").count() === 1, "dimension-unavailable");
    check(requests.every((url) => new URL(url).origin === web.origin), "browser-boundary");
    check((await fetch(new URL("/api/v1/performance/historical", web))).status === 404, "no-web-proxy");
    console.log("PASS all eight finite slices, responsive widths, unavailable states, browser boundary, no web A12 proxy");
  } finally { await browser.close(); }
}

run().catch((error) => { console.error(`FAIL private release smoke: ${error instanceof Error ? error.message.replace(/[^a-z0-9-]/gi, "-") : "unknown"}`); process.exitCode = 1; });
