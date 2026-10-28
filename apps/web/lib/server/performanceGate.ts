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
 * default to off, and neither is derived from the other -- enabling the
 * engine's does not publish the page, and enabling this one does not
 * make the engine answer.
 *
 * Deliberate properties, each one a repeat of a lesson already paid for:
 *
 * - **Default off.** Anything other than the exact string `"true"`,
 *   including an unset variable, leaves the page a framework 404 and the
 *   navigation entry absent.
 * - **Process environment only, never `.env`** (the D182 lesson): a
 *   shared `.env` file travels with the repository and would publish the
 *   surface by being checked in. The operator sets this in the process
 *   environment of a genuinely access-restricted environment.
 * - **Never `NEXT_PUBLIC_`.** The flag must not reach the browser
 *   bundle, where it would be readable and, worse, suggest that hiding a
 *   client-side route were a boundary.
 * - **Read at request time, inside a function**, so `next build` never
 *   bakes the decision into the output and a build artifact is not
 *   quietly "the enabled one".
 *
 * Hiding the nav link is cosmetic and is *not* the boundary: the page
 * itself calls `notFound()`, so every path under `/performance` is a
 * framework 404 with no handler behind it to reach by guessing.
 *
 * That distinction has one practical consequence worth stating. The page
 * is `force-dynamic`, so its gate check runs on every request and is
 * always current. The root layout, which decides whether the nav link
 * exists, is prerendered, so the link reflects the value present when
 * the app was built. Both directions fail safe -- a build without the
 * flag yields no link and a 404, and a build with it yields a link whose
 * target still 404s unless the serving process also has the flag -- so
 * an operator enabling the surface sets it for the build and the runtime
 * of the same restricted environment.
 */

export const PERFORMANCE_UI_GATE_ENV_VAR = "VSIGNAL_PERFORMANCE_UI_ENABLED";

export function isPerformanceUiEnabled(): boolean {
  return process.env[PERFORMANCE_UI_GATE_ENV_VAR] === "true";
}
