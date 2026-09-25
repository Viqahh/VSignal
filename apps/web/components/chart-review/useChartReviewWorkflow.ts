"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { postChartReview, saveHistoryEntry, ApiError, type CaptureToken } from "../../lib/api/client";
import { validateChartFile } from "../../lib/product/chartImageValidation";
import type { ChartReviewResult } from "../../lib/contracts/chartReview";
import type { HistoryEntryDetail } from "../../lib/contracts/history";
import {
  chartReviewMarketOptions,
  chartReviewTimeframes,
  DEFAULT_MARKET_VALUE,
  findMarketOption,
} from "../../lib/product/markets";
import type { V3Timeframe } from "../../lib/product/v3Constants";
import type { AsyncState, SaveState } from "../analysis/useAnalysisWorkflow";
import { useMarketCatalog } from "../markets/useMarketCatalog";

const IDLE: AsyncState<never> = { status: "idle", data: null, errorCode: null };

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

export function useChartReviewWorkflow() {
  const catalogOptions = useMarketCatalog();
  const marketOptions = useMemo(
    () => chartReviewMarketOptions(catalogOptions),
    [catalogOptions],
  );
  const [market, setMarketState] = useState(DEFAULT_MARKET_VALUE);
  const selectedMarket = useMemo(
    () => findMarketOption(marketOptions, market) ?? marketOptions[0],
    [marketOptions, market],
  );
  const timeframeOptions = useMemo(
    () => selectedMarket ? chartReviewTimeframes(selectedMarket) : [],
    [selectedMarket],
  );
  const [timeframe, setTimeframeState] = useState<V3Timeframe>("H1");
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

  function setMarket(next: string) {
    const option = findMarketOption(marketOptions, next);
    if (!option) return;
    setMarketState(next);
    const nextTimeframe = chartReviewTimeframes(option)[0];
    if (nextTimeframe) setTimeframeState(nextTimeframe);
    resetSelectionState();
  }

  function setTimeframe(next: V3Timeframe) {
    if (!timeframeOptions.includes(next)) return;
    setTimeframeState(next);
    resetSelectionState();
  }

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
      if (!selectedMarket) return;
      const selectedSymbol = selectedMarket.selection.kind === "CRYPTO"
        ? selectedMarket.selection.symbol
        : selectedMarket.selection.instrument;
      const { data, captureToken: token } = await postChartReview(
        selectedSymbol,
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
  }, [file, selectedMarket, timeframe, invalidateSavable]);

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
    market,
    marketOptions,
    timeframe,
    timeframeOptions,
    setMarket,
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
