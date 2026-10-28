/**
 * A test-only HTTP spy that stands in for the engine and **counts**.
 *
 * The A12E preview's central claim is that the server makes no engine
 * request at all. The first attempt asserted that the Next process's
 * stdout never mentioned a performance path — but the stub engine does
 * not log, so its silence proved nothing. Absence has to be observed,
 * not inferred from something that was never going to speak.
 *
 * So this process records every request it receives and exposes the
 * tally at `/__spy`. A test reads the tally, and — importantly — can
 * first prove the spy *does* count by sending it one request itself.
 * Without that positive control a broken spy and a silent server are
 * indistinguishable, which is the same mistake in a new place.
 *
 * It answers every other path with `503`, so if the preview ever did
 * call out, it would be recorded here and would still receive nothing.
 */

import { createServer } from "node:http";

const PORT = Number(process.env.SPY_PORT ?? 8124);

/** Every request seen, except reads of the tally itself. */
const seen = [];

const server = createServer((request, response) => {
  const url = new URL(request.url ?? "/", `http://127.0.0.1:${PORT}`);

  if (url.pathname === "/__spy") {
    if (url.searchParams.get("reset") === "true") seen.length = 0;
    const body = JSON.stringify({ count: seen.length, requests: seen });
    response.writeHead(200, {
      "content-type": "application/json",
      "content-length": Buffer.byteLength(body),
    });
    response.end(body);
    return;
  }

  seen.push(`${request.method ?? "GET"} ${url.pathname}${url.search}`);
  const body = JSON.stringify({
    detail: { code: "SPY", message: "this request should not have happened" },
  });
  response.writeHead(503, {
    "content-type": "application/json",
    "content-length": Buffer.byteLength(body),
  });
  response.end(body);
});

server.listen(PORT, "127.0.0.1");
