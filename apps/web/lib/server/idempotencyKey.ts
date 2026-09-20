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

import { isCanonicalUuid } from "./uuid";

export function isValidIdempotencyKey(value: string | null): value is string {
  return isCanonicalUuid(value);
}
