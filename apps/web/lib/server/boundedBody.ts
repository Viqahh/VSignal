import { MAX_CHART_IMAGE_BYTES } from "../product/constants";
import { BffError } from "./engineFetch";

/**
 * Bounded streaming body reader for the chart-review BFF route.
 *
 * Mirrors the accepted engine's own `app/api/chart_upload.py` hardening:
 * never `await request.arrayBuffer()` on an arbitrary unbounded incoming
 * request and only check the size afterward -- that would let a
 * malicious client force this Next.js server to materialize an
 * arbitrarily large body before any limit is enforced. Instead, a
 * present `Content-Length` is used as an early, defense-in-depth check,
 * and the request body is then read in bounded chunks via its own
 * `ReadableStream`, aborting as soon as more than `MAX_CHART_IMAGE_BYTES`
 * has been received -- the streaming byte counter remains authoritative
 * regardless of whether `Content-Length` is absent, understates the real
 * body size, or is otherwise untrustworthy. The accepted engine's own
 * `MAX_CHART_IMAGE_BYTES` (8 MiB) remains defense-in-depth after this.
 */
export async function readBoundedBody(
  request: Request,
  maxBytes: number = MAX_CHART_IMAGE_BYTES,
): Promise<Uint8Array> {
  const contentLengthHeader = request.headers.get("content-length");
  if (contentLengthHeader !== null) {
    const contentLength = Number(contentLengthHeader);
    if (!Number.isFinite(contentLength) || contentLength < 0 || !Number.isInteger(contentLength)) {
      throw new BffError("INVALID_CONTENT_LENGTH", 400, "invalid Content-Length header");
    }
    if (contentLength > maxBytes) {
      throw new BffError("IMAGE_TOO_LARGE", 413, "chart image exceeds the maximum allowed size");
    }
    if (contentLength === 0) {
      throw new BffError("EMPTY_IMAGE", 422, "chart image is empty");
    }
  }

  const body = request.body;
  if (!body) {
    throw new BffError("EMPTY_IMAGE", 422, "chart image is empty");
  }

  const reader = body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    if (!value || value.byteLength === 0) continue;
    total += value.byteLength;
    if (total > maxBytes) {
      await reader.cancel();
      throw new BffError("IMAGE_TOO_LARGE", 413, "chart image exceeds the maximum allowed size");
    }
    chunks.push(value);
  }

  if (total === 0) {
    throw new BffError("EMPTY_IMAGE", 422, "chart image is empty");
  }

  const merged = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return merged;
}
