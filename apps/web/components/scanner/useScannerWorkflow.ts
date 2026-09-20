"use client";

import { useCallback, useRef, useState } from "react";
import { runScanner, ApiError } from "../../lib/api/client";
import type { DailyScannerResult, ScannerTimeframe } from "../../lib/contracts/scanner";
import { DEFAULT_TIMEFRAME } from "../../lib/product/constants";

export type ScannerStatus = "idle" | "loading" | "success" | "error";

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

/**
 * A6 scanner workflow state. Deliberately manual-only: there is no scan
 * on initial mount and no polling/auto-refresh timer -- the user must
 * press "Jalankan Scanner" explicitly (§38/§39).
 *
 * Race-safe exactly like `useAnalysisWorkflow`: every scan request
 * carries a monotonically increasing request ID and its own
 * `AbortController`; changing timeframe aborts any in-flight request and
 * clears the previous (now timeframe-incompatible) result, so a stale
 * response for an old timeframe can never overwrite a newer one (§48).
 * One scan response is one coherent snapshot -- there is no partial
 * merge between two scan generations (§49/§50).
 */
export function useScannerWorkflow() {
  const [timeframe, setTimeframeState] = useState<ScannerTimeframe>(
    DEFAULT_TIMEFRAME as ScannerTimeframe,
  );
  const [status, setStatus] = useState<ScannerStatus>("idle");
  const [result, setResult] = useState<DailyScannerResult | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);

  const requestId = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  const setTimeframe = useCallback((next: ScannerTimeframe) => {
    controllerRef.current?.abort();
    requestId.current += 1;
    setTimeframeState(next);
    setStatus("idle");
    setResult(null);
    setErrorCode(null);
  }, []);

  const runScan = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const id = ++requestId.current;

    setStatus("loading");
    setErrorCode(null);

    try {
      const data = await runScanner(timeframe, controller.signal);
      if (requestId.current !== id) return;
      setResult(data);
      setStatus("success");
    } catch (error) {
      if (isAbortError(error)) return;
      if (requestId.current !== id) return;
      setStatus("error");
      setErrorCode(error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR");
    }
  }, [timeframe]);

  return { timeframe, setTimeframe, status, result, errorCode, runScan };
}
