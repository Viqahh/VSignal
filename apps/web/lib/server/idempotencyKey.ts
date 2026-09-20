/**
 * Server-only `Idempotency-Key` syntax validation for the History BFF
 * (D100 Finding 6).
 *
 * The A5 contract places basic idempotency-key validation in the Next
 * BFF, ahead of any upstream engine call -- the engine already validates
 * it again (defense in depth, not a second source of business
 * idempotency semantics), but an obviously-malformed key should never
 * cost an upstream request. This is syntax-only: a canonical UUID
 * string, case-insensitive, no other business meaning is inferred here.
 */

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isValidIdempotencyKey(value: string | null): value is string {
  return value !== null && UUID_PATTERN.test(value);
}
