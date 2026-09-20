"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { postChartReview, ApiError } from "../../lib/api/client";
import { validateChartFile } from "../../lib/product/chartImageValidation";
import type { ChartReviewResult } from "../../lib/contracts/chartReview";
import type { Symbol, Timeframe } from "../../lib/product/constants";
import type { AsyncState } from "../analysis/useAnalysisWorkflow";

const IDLE: AsyncState<never> = { status: "idle", data: null, errorCode: null };

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function useChartReviewWorkflow() {
  const [symbol, setSymbolState] = useState<Symbol>("BTCUSDT" as Symbol);
  const [timeframe, setTimeframeState] = useState<Timeframe>("H1" as Timeframe);
  const [file, setFile] = useState<File | null>(null);
  const [clientError, setClientError] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [result, setResult] = useState<AsyncState<ChartReviewResult>>(IDLE);

  const requestId = useRef(0);
  const controller = useRef<AbortController | null>(null);

  const revokePreview = useCallback(() => {
    setPreviewUrl((current) => {
      if (current) URL.revokeObjectURL(current);
      return null;
    });
  }, []);

  useEffect(() => revokePreview, [revokePreview]);

  const resetSelectionState = useCallback(() => {
    controller.current?.abort();
    requestId.current += 1;
    setResult(IDLE);
  }, []);

  const setSymbol = useCallback(
    (next: Symbol) => {
      setSymbolState(next);
      resetSelectionState();
    },
    [resetSelectionState],
  );

  const setTimeframe = useCallback(
    (next: Timeframe) => {
      setTimeframeState(next);
      resetSelectionState();
    },
    [resetSelectionState],
  );

  const selectFile = useCallback(
    (next: File | null) => {
      revokePreview();
      resetSelectionState();
      setClientError(null);
      setFile(next);
      if (!next) return;

      const validation = validateChartFile(next);
      if (!validation.ok) {
        setClientError(validation.message);
        return;
      }
      setPreviewUrl(URL.createObjectURL(next));
    },
    [revokePreview, resetSelectionState],
  );

  const runReview = useCallback(async () => {
    if (!file) return;
    const validation = validateChartFile(file);
    if (!validation.ok) {
      setClientError(validation.message);
      return;
    }

    controller.current?.abort();
    const abort = new AbortController();
    controller.current = abort;
    const currentRequestId = ++requestId.current;

    setResult({ status: "loading", data: null, errorCode: null });

    try {
      const data = await postChartReview(symbol, timeframe, file, abort.signal);
      if (requestId.current !== currentRequestId) return;
      setResult({ status: "success", data, errorCode: null });
    } catch (error) {
      if (isAbortError(error)) return;
      if (requestId.current !== currentRequestId) return;
      const code = error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR";
      setResult({ status: "error", data: null, errorCode: code });
    }
  }, [file, symbol, timeframe]);

  return {
    symbol,
    timeframe,
    setSymbol,
    setTimeframe,
    file,
    previewUrl,
    clientError,
    selectFile,
    result,
    runReview,
  };
}
