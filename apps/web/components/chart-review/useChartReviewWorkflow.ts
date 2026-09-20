"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { postChartReview, saveHistoryEntry, ApiError, type CaptureToken } from "../../lib/api/client";
import { validateChartFile } from "../../lib/product/chartImageValidation";
import type { ChartReviewResult } from "../../lib/contracts/chartReview";
import type { HistoryEntryDetail } from "../../lib/contracts/history";
import type { Symbol, Timeframe } from "../../lib/product/constants";
import type { AsyncState, SaveState } from "../analysis/useAnalysisWorkflow";

const IDLE: AsyncState<never> = { status: "idle", data: null, errorCode: null };

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

export function useChartReviewWorkflow() {
  const [symbol, setSymbolState] = useState<Symbol>("BTCUSDT" as Symbol);
  const [timeframe, setTimeframeState] = useState<Timeframe>("H1" as Timeframe);
  const [file, setFile] = useState<File | null>(null);
  const [clientError, setClientError] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [result, setResult] = useState<AsyncState<ChartReviewResult>>(IDLE);

  const [captureToken, setCaptureToken] = useState<CaptureToken>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [savedEntryId, setSavedEntryId] = useState<string | null>(null);

  const requestId = useRef(0);
  const saveRequestId = useRef(0);
  const controller = useRef<AbortController | null>(null);
  const idempotencyKeyRef = useRef<string | null>(null);

  const revokePreview = useCallback(() => {
    setPreviewUrl((current) => {
      if (current) URL.revokeObjectURL(current);
      return null;
    });
  }, []);

  useEffect(() => revokePreview, [revokePreview]);

  const invalidateSavable = useCallback(() => {
    saveRequestId.current += 1;
    idempotencyKeyRef.current = null;
    setCaptureToken(null);
    setSaveState("idle");
    setSavedEntryId(null);
  }, []);

  const resetSelectionState = useCallback(() => {
    controller.current?.abort();
    requestId.current += 1;
    setResult(IDLE);
    invalidateSavable();
  }, [invalidateSavable]);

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
    invalidateSavable();

    try {
      const { data, captureToken: token } = await postChartReview(
        symbol,
        timeframe,
        file,
        abort.signal,
      );
      if (requestId.current !== currentRequestId) return;
      setResult({ status: "success", data, errorCode: null });
      if (token) {
        idempotencyKeyRef.current = newIdempotencyKey();
        setCaptureToken(token);
      }
    } catch (error) {
      if (isAbortError(error)) return;
      if (requestId.current !== currentRequestId) return;
      const code = error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR";
      setResult({ status: "error", data: null, errorCode: code });
    }
  }, [file, symbol, timeframe, invalidateSavable]);

  const saveCurrentToHistory = useCallback(async (): Promise<HistoryEntryDetail | null> => {
    if (result.status !== "success" || !result.data || !captureToken || !idempotencyKeyRef.current) {
      return null;
    }
    const requestIdForSave = ++saveRequestId.current;
    const idempotencyKey = idempotencyKeyRef.current;
    const artifact = result.data;

    setSaveState("saving");
    try {
      const entry = await saveHistoryEntry({
        artifactType: "CHART_REVIEW",
        artifact,
        captureToken,
        idempotencyKey,
      });
      if (saveRequestId.current !== requestIdForSave) return null;
      setSaveState("success");
      setSavedEntryId(entry.id);
      return entry;
    } catch {
      if (saveRequestId.current !== requestIdForSave) return null;
      setSaveState("error");
      return null;
    }
  }, [result, captureToken]);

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
    captureToken,
    saveState,
    savedEntryId,
    saveCurrentToHistory,
  };
}
