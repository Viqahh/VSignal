/**
 * A test-only stand-in for the gated A12B analytics endpoints.
 *
 * The Performance page reads the engine **server-side**, on purpose:
 * there is no `app/api/performance/**` proxy, so a Playwright
 * `page.route()` interception -- which only sees browser traffic --
 * cannot reach it. This process is therefore what the Next server talks
 * to during the end-to-end run.
 *
 * It serves the same `tests/fixtures/performance.json` payloads the unit
 * suite validates against the accepted contract, so both suites exercise
 * one shape. It performs no analysis, holds no real evidence, and is
 * never part of the application.
 */

import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const fixtures = JSON.parse(
  readFileSync(join(here, "..", "..", "fixtures", "performance.json"), "utf-8"),
);

const PORT = Number(process.env.STUB_ENGINE_PORT ?? 8123);

function json(response, status, body) {
  const payload = JSON.stringify(body);
  response.writeHead(status, {
    "content-type": "application/json",
    "content-length": Buffer.byteLength(payload),
  });
  response.end(payload);
}

const server = createServer((request, response) => {
  const url = new URL(request.url ?? "/", `http://127.0.0.1:${PORT}`);

  if (url.pathname === "/health") {
    return json(response, 200, { status: "ok" });
  }

  if (url.pathname === "/api/v1/performance/historical") {
    // TP3 stands in for a population the engine refuses to describe, so
    // the withheld state is exercised end to end.
    if (url.searchParams.get("population") === "risk-v0.3/TP3") {
      return json(response, 403, {
        detail: {
          code: "POPULATION_BELOW_DISCLOSURE_FLOOR",
          message: "performance evidence not available",
        },
      });
    }
    return json(response, 200, {
      ...fixtures.historical,
      population: url.searchParams.get("population") ?? "risk-v0.3/TP1",
      dimension: url.searchParams.get("dimension") ?? "requested_strategy",
    });
  }

  if (url.pathname === "/api/v1/performance/forward") {
    if (url.searchParams.get("level") === "3") {
      return json(response, 403, {
        detail: {
          code: "POPULATION_BELOW_DISCLOSURE_FLOOR",
          message: "performance evidence not available",
        },
      });
    }
    const level = url.searchParams.get("level") ?? "1";
    return json(response, 200, {
      ...fixtures.forward,
      population: {
        family: url.searchParams.get("family") ?? "CRYPTO",
        target_level: level,
        target_label: level === "PRIMARY" ? "PRIMARY" : `TP${level}`,
      },
    });
  }

  // Everything else is outside this stub's remit, exactly as an engine
  // with no analytics router mounted would answer.
  return json(response, 404, { detail: "Not Found" });
});

server.listen(PORT, "127.0.0.1");
