import {
  ALLOWED_CHART_IMAGE_MIME_TYPES,
  MAX_CHART_IMAGE_BYTES,
  isAllowedChartImageMimeType,
  type ChartImageMimeType,
} from "./constants";

const PNG_SIGNATURE = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
const JPEG_SIGNATURE = [0xff, 0xd8, 0xff];

function startsWith(bytes: Uint8Array, signature: number[]): boolean {
  if (bytes.length < signature.length) return false;
  return signature.every((byte, index) => bytes[index] === byte);
}

function isWebp(bytes: Uint8Array): boolean {
  if (bytes.length < 12) return false;
  const riff = String.fromCharCode(bytes[0], bytes[1], bytes[2], bytes[3]);
  const webp = String.fromCharCode(bytes[8], bytes[9], bytes[10], bytes[11]);
  return riff === "RIFF" && webp === "WEBP";
}

/** Strip `; charset=...`-style parameters and normalize case/whitespace,
 * mirroring the accepted engine's `normalize_chart_mime_type()`. */
export function normalizeMimeType(contentType: string | null): string | null {
  if (!contentType) return null;
  const token = contentType.split(";", 1)[0]?.trim().toLowerCase();
  return token && token.length > 0 ? token : null;
}

/**
 * Minimal format-signature consistency check -- mirrors the accepted
 * engine's `app/api/chart_upload.py::validate_chart_image_signature`.
 * Not full image decoding; a client-controlled MIME type alone is not
 * trusted evidence of the actual byte format.
 */
export function matchesDeclaredSignature(mimeType: ChartImageMimeType, bytes: Uint8Array): boolean {
  if (mimeType === "image/png") return startsWith(bytes, PNG_SIGNATURE);
  if (mimeType === "image/jpeg") return startsWith(bytes, JPEG_SIGNATURE);
  if (mimeType === "image/webp") return isWebp(bytes);
  return false;
}

export type ChartFileValidationResult =
  | { ok: true; mimeType: ChartImageMimeType }
  | { ok: false; code: "UNSUPPORTED_IMAGE_MEDIA_TYPE" | "IMAGE_TOO_LARGE" | "EMPTY_IMAGE"; message: string };

/** Client-side pre-validation before a BFF request is even made. The
 * backend remains authoritative regardless -- this exists only to give
 * the user immediate feedback and avoid an obviously-doomed upload. */
export function validateChartFile(file: { type: string; size: number }): ChartFileValidationResult {
  if (file.size === 0) {
    return { ok: false, code: "EMPTY_IMAGE", message: "File gambar kosong." };
  }
  if (file.size > MAX_CHART_IMAGE_BYTES) {
    return {
      ok: false,
      code: "IMAGE_TOO_LARGE",
      message: "Ukuran gambar melebihi batas maksimum 8 MB.",
    };
  }
  if (!isAllowedChartImageMimeType(file.type)) {
    return {
      ok: false,
      code: "UNSUPPORTED_IMAGE_MEDIA_TYPE",
      message: `Format gambar tidak didukung. Gunakan ${ALLOWED_CHART_IMAGE_MIME_TYPES.join(", ")}.`,
    };
  }
  return { ok: true, mimeType: file.type };
}
