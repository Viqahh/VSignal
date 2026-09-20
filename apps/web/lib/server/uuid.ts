/**
 * Server-only canonical UUID syntax check (D101 Finding B), shared by
 * every BFF boundary that needs to validate a client-supplied UUID
 * before doing any upstream engine work -- the History path parameter
 * and the `Idempotency-Key` header alike. Deliberately strict, not a
 * permissive parser: exactly `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`,
 * hexadecimal, case-insensitive. No version/variant-bit constraint is
 * enforced -- this is a syntax check only, mirroring the engine's own
 * `UUID(...)` parse, not a second source of business semantics.
 */

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isCanonicalUuid(value: string | null): value is string {
  return value !== null && UUID_PATTERN.test(value);
}
