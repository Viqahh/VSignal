/**
 * A12C: the web-side availability gate for the Performance surface.
 *
 * **This is not authentication.** A13 owns access control and the
 * publication decision; A12 was accepted on the explicit condition that
 * forward analytics stay *unreachable* in any publicly reachable
 * deployment until that decision exists (design §B.0).
 *
 * The engine already refuses to mount its own analytics router unless
 * `VSIGNAL_FORWARD_ANALYTICS_EXPOSED` is set in its process environment.
 * That gate protects the engine, not this app: the web deployment is the
 * publicly reachable one, so it carries its own independent gate. Both
 * default to off, and neither is derived from the other.
 *
 * ## Why reading `process.env` is not, by itself, a `.env` boundary
 *
 * An earlier version of this module claimed that reading `process.env`
 * directly meant a `.env` file could not enable the surface. **That was
 * false**, and external review was right to reject it. Next.js loads
 * `.env`, `.env.local`, `.env.<mode>` and `.env.<mode>.local` into
 * `process.env` before any application code runs, so by the time this
 * function reads the variable, a value from a checked-in file and a
 * value an operator exported are indistinguishable. The engine's
 * equivalent gate does not have this problem -- nothing loads dotenv
 * files into that process -- so the D182 lesson did not transfer, and
 * repeating its wording here was the mistake.
 * `tests/unit/performanceGate.env.test.ts` proves the real loader's
 * behaviour against `@next/env` rather than a mock.
 *
 * ## What is enforced instead
 *
 * Activation now requires **two independent facts**:
 *
 * 1. `VSIGNAL_PERFORMANCE_UI_ENABLED` is exactly `"true"`; and
 * 2. **no `.env*` file in the project root declares that variable** --
 *    established positively by reading them, not assumed.
 *
 * So a dotenv file cannot enable the surface, and it cannot be used to
 * enable it either: naming the variable in such a file *disables* the
 * gate regardless of its value, because the activation can no longer be
 * attributed to a deliberate act outside the repository. Anything that
 * prevents establishing absence -- an unreadable directory, a file that
 * cannot be read -- also refuses, since absence must be proved rather
 * than inferred from a failure (the D196 lesson).
 *
 * This P4X release also refuses the entire page on Vercel, including
 * a stale Showcase configuration. Other public hosts still require an
 * operator reachability boundary.
 *
 * The flag is never `NEXT_PUBLIC_`, so it cannot reach the browser
 * bundle, and it is read at request time, so `next build` never bakes
 * the decision into the output.
 *
 * ## The limitation this does not close
 *
 * This establishes the activation's **provenance**, not the
 * environment's **reachability** on hosts other than Vercel. An operator
 * who exports the variable on another publicly reachable host can still
 * enable the surface. Restricting those hosts remains an operator and A13
 * responsibility.
 *
 * Hiding the nav link is cosmetic and is *not* the boundary: proxy.ts
 * returns HTTP 404 before streaming, and the page also calls `notFound()`
 * before any evidence read. The page is `force-dynamic`, so its check runs
 * on every request; the root
 * layout, which decides whether the nav link exists, is prerendered, so
 * the link reflects the value present when the app was built. Both
 * directions fail safe.
 */

import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

export const PERFORMANCE_UI_GATE_ENV_VAR = "VSIGNAL_PERFORMANCE_UI_ENABLED";

/** `VAR=`, `VAR =`, `export VAR=` -- any declaration, whatever the value. */
export type GateProvenance = "absent" | "declared" | "unverifiable";

/**
 * Whether any `.env*` file in `root` declares the gate variable.
 *
 * Every `.env*` entry is inspected, not only the four Next.js loads for
 * the current mode: the set it loads depends on `NODE_ENV`, and a file
 * that is inert today becomes live under a different mode. Being
 * over-broad here only ever refuses.
 *
 * ponytail: no cache -- a handful of small reads on a gated internal
 * page is not worth a staleness bug. Cache by root if it ever shows up
 * in a profile.
 */
export function gateProvenance(
  root: string = process.cwd(),
  variable = PERFORMANCE_UI_GATE_ENV_VAR,
): GateProvenance {
  const declaration = new RegExp(`^\\s*(?:export\\s+)?${variable}\\s*=`, "m");
  let entries: string[];
  try {
    entries = readdirSync(root).filter((name) => name.startsWith(".env"));
  } catch {
    return "unverifiable";
  }
  for (const entry of entries) {
    let contents: string;
    try {
      contents = readFileSync(join(root, entry), "utf-8");
    } catch {
      // A `.env*` that exists but cannot be read could declare it.
      return "unverifiable";
    }
    if (declaration.test(contents)) return "declared";
  }
  return "absent";
}

export function isPerformanceUiEnabled(root?: string): boolean {
  if (process.env[PERFORMANCE_UI_GATE_ENV_VAR] !== "true") return false;
  return gateProvenance(root) === "absent";
}

export const PERFORMANCE_SHOWCASE_ENV_VAR = "VSIGNAL_PERFORMANCE_SHOWCASE";
export const LOCAL_RELEASE_PREVIEW_ENV_VAR = "VSIGNAL_LOCAL_HISTORICAL_PREVIEW";
export const PUBLIC_RELEASE_ENV_VAR = "VSIGNAL_PUBLIC_HISTORICAL_RELEASE";

export function onlyLoopbackTcpListeners(output: string): boolean {
  const sockets = output.split("\n").filter((line) => line.startsWith("n"));
  return sockets.length > 0 && sockets.every((line) => /^n127\.0\.0\.1:\d+$/.test(line));
}

/** shortcut: macOS lsof limits this preview to local Macs; add OS-specific inspection if needed. */
export function localPreviewListenerIsLoopback(): boolean {
  try {
    const output = execFileSync(
      "/usr/sbin/lsof",
      ["-nP", "-F", "n", "-a", "-p", String(process.pid), "-iTCP", "-sTCP:LISTEN"],
      { encoding: "utf8", timeout: 1000, maxBuffer: 4096 },
    );
    return onlyLoopbackTcpListeners(output);
  } catch {
    return false;
  }
}

/**
 * How `/performance` should answer this request.
 *
 * - `"authorized"` — the real surface, reading real evidence. Requires
 *   the D201 gate above, provenance included.
 * - `"showcase"` — a public **UI preview**: the accepted layout with
 *   every value absent. It reads **no evidence at all**, so there is
 *   nothing for a query parameter, a crafted route or a client request
 *   to reach. Safe to enable publicly, which is why it does not carry
 *   the dotenv-provenance requirement: enabling it from a `.env` file
 *   discloses nothing, because the mode's defining property is that it
 *   fetches nothing.
 * - `"off"` — the default, and a framework 404.
 * - `"local_historical_preview"` — one verified aggregate from private
 *   files, for a process actually bound to loopback.
 * - `"public_historical_release"` — a separately approved fixed release;
 *   the reader currently has no approved hash and returns Showcase.
 *
 * **Conflicting flags are refused, not resolved.** An ambiguous
 * configuration gets the safe answer: nothing.
 *
 * The mode is decided here, from the process environment, and **never
 * from the request**. No query parameter, header or path can select or
 * leave showcase mode.
 */
export type PerformanceMode =
  | "authorized"
  | "showcase"
  | "local_historical_preview"
  | "public_historical_release"
  | "off";

export function isPerformanceShowcaseEnabled(): boolean {
  return process.env[PERFORMANCE_SHOWCASE_ENV_VAR] === "true";
}

export function performanceMode(root?: string): PerformanceMode {
  // This release keeps Signal Performance on the restricted local Mac only.
  if (process.env.VERCEL) return "off";
  /*
    The conflict is read from the **raw** values, before the authorized
    gate's own provenance check runs.

    Corrected at D208. The first version compared the showcase flag
    against `isPerformanceUiEnabled()`, which is already false when a
    `.env` file declares the authorized variable. So an operator who set
    both to "true" *and* tripped the dotenv guard fell through to
    `showcase` -- the ambiguity silently resolved itself into serving a
    page, by way of a failure. A failed provenance check says the
    authorized activation cannot be trusted; it does not say the
    operator meant the preview. Both flags literally "true" is refused
    on its own terms.
  */
  const showcaseRequested = isPerformanceShowcaseEnabled();
  const authorizedRequested =
    process.env[PERFORMANCE_UI_GATE_ENV_VAR] === "true";
  const localRequested = process.env[LOCAL_RELEASE_PREVIEW_ENV_VAR] === "true";
  const publicRequested = process.env[PUBLIC_RELEASE_ENV_VAR] === "true";
  if ([showcaseRequested, authorizedRequested, localRequested, publicRequested].filter(Boolean).length > 1) return "off";
  if (localRequested) {
    return process.platform === "darwin" && process.env.NODE_ENV === "production" && ![
      "VERCEL", "CI", "NETLIFY", "K_SERVICE", "AWS_LAMBDA_FUNCTION_NAME",
      "FLY_APP_NAME", "RENDER", "DYNO",
    ].some((variable) => process.env[variable]) &&
      [
        LOCAL_RELEASE_PREVIEW_ENV_VAR,
        "VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH",
        "VSIGNAL_HISTORICAL_RELEASE_MANIFEST_PATH",
      ].every((variable) => gateProvenance(root, variable) === "absent") &&
      localPreviewListenerIsLoopback()
      ? "local_historical_preview" : "off";
  }
  if (publicRequested) {
    return gateProvenance(root, PUBLIC_RELEASE_ENV_VAR) === "absent"
      ? "public_historical_release" : "off";
  }
  if (isPerformanceUiEnabled(root)) return "authorized";
  return showcaseRequested ? "showcase" : "off";
}
