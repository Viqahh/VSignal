import { z } from "zod";

/**
 * Every Decimal-valued field in the accepted engine's JSON responses
 * (pydantic `Decimal`/`DecimalStr`) serializes as a JSON *string* --
 * pydantic v2's default JSON mode for `Decimal` -- never a number. This
 * schema is used for every authoritative price/quantity field so the
 * frontend never silently parses it into a JS float as the canonical
 * value. Display formatting (lib/format/decimal.ts) operates on this
 * string directly.
 */
export const decimalString = z.string().refine((value) => !Number.isNaN(Number(value)), {
  message: "expected a numeric decimal string",
});

export const isoDatetimeString = z.string().refine((value) => !Number.isNaN(Date.parse(value)), {
  message: "expected an ISO-8601 datetime string",
});

export const isoDateOrDatetimeString = z.string().refine(
  (value) => /^\d{4}-\d{2}-\d{2}$/.test(value) || !Number.isNaN(Date.parse(value)),
  { message: "expected an ISO-8601 date or datetime string" },
);

/** The accepted engine's stable public error shape. */
export const engineErrorSchema = z.object({
  detail: z.object({
    code: z.string(),
    message: z.string(),
  }),
});
export type EngineError = z.infer<typeof engineErrorSchema>;
