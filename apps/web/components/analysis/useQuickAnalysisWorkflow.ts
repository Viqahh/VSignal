"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import {
  ApiError,
  fetchCrossAssetDeterministicAnalysis,
  fetchCrossAssetSnapshotExplanation,
  saveHistoryEntry,
  type CaptureToken,
} from "../../lib/api/client";
import type { CrossAssetAnalysis } from "../../lib/contracts/crossAssetAnalysis";
import {
  DEFAULT_MARKET_VALUE,
  automaticStyle,
  compatibleTimeframes,
  findMarketOption,
  isCryptoSelection,
  type SupervisorTimeframe,
} from "../../lib/product/markets";
import {
  isSupportedTimeframe,
  SUPPORTED_TIMEFRAMES,
} from "../../lib/product/constants";
import { useMarketCatalog } from "../markets/useMarketCatalog";
import { useAnalysisWorkflow, type AsyncState, type SaveState } from "./useAnalysisWorkflow";

const IDLE: AsyncState<never> = { status: "idle", data: null, errorCode: null };

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function useQuickAnalysisWorkflow() {
  const {
    symbol: cryptoSymbol,
    timeframe: cryptoTimeframe,
    setSymbol: setCryptoSymbol,
    setTimeframe: setCryptoTimeframe,
    analysis: cryptoAnalysis,
    explanation,
    snapshotReplaced,
    runAnalysis: runCryptoAnalysis,
    runExplanation,
    savable,
    saveState,
    saveCurrentToHistory,
  } = useAnalysisWorkflow();
  const marketOptions = useMarketCatalog();
  const [market, setMarketState] = useState(DEFAULT_MARKET_VALUE);
  const [crossTimeframe, setCrossTimeframe] = useState<SupervisorTimeframe>("M15");
  const [crossAnalysis, setCrossAnalysis] = useState<AsyncState<CrossAssetAnalysis>>(IDLE);
  const [crossExplanation, setCrossExplanation] = useState<AsyncState<null>>(IDLE);
  const [captureToken, setCaptureToken] = useState<CaptureToken>(null);
  const [crossSaveState, setCrossSaveState] = useState<SaveState>("idle");
  const requestId = useRef(0);
  const explanationRequestId = useRef(0);
  const saveRequestId = useRef(0);
  const idempotencyKeyRef = useRef<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const explanationControllerRef = useRef<AbortController | null>(null);
  const crossArtifactRef = useRef<CrossAssetAnalysis | null>(null);
  const crossExplanationTokenRef = useRef<string | null>(null);

  const selectedOption = useMemo(
    () => findMarketOption(marketOptions, market) ?? marketOptions[0],
    [marketOptions, market],
  );
  const isCrypto = isCryptoSelection(selectedOption.selection);
  const timeframe = isCrypto ? cryptoTimeframe : crossTimeframe;
  const timeframeOptions: readonly SupervisorTimeframe[] = isCrypto
    ? SUPPORTED_TIMEFRAMES
    : compatibleTimeframes(selectedOption);

  const invalidateCrossSave = useCallback(() => {
    saveRequestId.current += 1;
    idempotencyKeyRef.current = null;
    setCaptureToken(null);
    setCrossSaveState("idle");
  }, []);

  const resetCross = useCallback(() => {
    controllerRef.current?.abort();
    explanationControllerRef.current?.abort();
    requestId.current += 1;
    explanationRequestId.current += 1;
    crossArtifactRef.current = null;
    crossExplanationTokenRef.current = null;
    setCrossAnalysis(IDLE);
    setCrossExplanation(IDLE);
    invalidateCrossSave();
  }, [invalidateCrossSave]);

  const setMarket = useCallback(
    (next: string) => {
      const option = findMarketOption(marketOptions, next);
      if (!option) return;
      setMarketState(next);
      if (isCryptoSelection(option.selection)) {
        setCryptoSymbol(option.selection.symbol);
      } else {
        setCrossTimeframe(compatibleTimeframes(option)[0] ?? "M15");
        setCryptoSymbol(cryptoSymbol);
      }
      resetCross();
    },
    [cryptoSymbol, marketOptions, resetCross, setCryptoSymbol],
  );

  const setTimeframe = useCallback(
    (next: SupervisorTimeframe) => {
      if (isCrypto && isSupportedTimeframe(next)) setCryptoTimeframe(next);
      else setCrossTimeframe(next);
      resetCross();
    },
    [isCrypto, resetCross, setCryptoTimeframe],
  );

  const requestCrossExplanation = useCallback(async (
    artifact: CrossAssetAnalysis,
    token: string,
    analysisId: number,
  ) => {
    explanationControllerRef.current?.abort();
    const controller = new AbortController();
    explanationControllerRef.current = controller;
    const explanationId = ++explanationRequestId.current;
    setCrossExplanation({ status: "loading", data: null, errorCode: null });
    try {
      const result = await fetchCrossAssetSnapshotExplanation(
        artifact,
        token,
        controller.signal,
      );
      if (requestId.current !== analysisId || explanationRequestId.current !== explanationId) return;
      idempotencyKeyRef.current = result.captureToken ? crypto.randomUUID() : null;
      setCaptureToken(result.captureToken);
      setCrossAnalysis({ status: "success", data: result.data, errorCode: null });
      setCrossExplanation({ status: "success", data: null, errorCode: null });
    } catch (error) {
      if (isAbortError(error) || explanationRequestId.current !== explanationId) return;
      setCrossExplanation({
        status: "error",
        data: null,
        errorCode: error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR",
      });
    }
  }, []);

  const retryCrossExplanation = useCallback(async () => {
    if (!crossArtifactRef.current || !crossExplanationTokenRef.current) return;
    await requestCrossExplanation(
      crossArtifactRef.current,
      crossExplanationTokenRef.current,
      requestId.current,
    );
  }, [requestCrossExplanation]);

  const runAnalysis = useCallback(async () => {
    if (isCrypto) {
      await runCryptoAnalysis();
      return;
    }
    if (!selectedOption.analyzable || selectedOption.selection.kind !== "CROSS_ASSET") return;
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const id = ++requestId.current;
    setCrossAnalysis({ status: "loading", data: null, errorCode: null });
    invalidateCrossSave();
    try {
      const result = await fetchCrossAssetDeterministicAnalysis(
        {
          instrument: selectedOption.selection.instrument,
          timeframe:
            timeframe === "DAILY_REFERENCE" ? null : timeframe,
          style: automaticStyle(timeframe),
          strategy: "AUTO",
        },
        controller.signal,
      );
      if (requestId.current !== id) return;
      crossArtifactRef.current = result.data;
      crossExplanationTokenRef.current = result.explanationToken;
      setCrossAnalysis({ status: "success", data: result.data, errorCode: null });
      if (result.explanationToken) {
        void requestCrossExplanation(result.data, result.explanationToken, id);
      } else {
        setCrossExplanation({ status: "error", data: null, errorCode: "ENGINE_UPSTREAM_ERROR" });
      }
    } catch (error) {
      if (isAbortError(error) || requestId.current !== id) return;
      setCrossAnalysis({
        status: "error",
        data: null,
        errorCode: error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR",
      });
    }
  }, [
    invalidateCrossSave,
    isCrypto,
    requestCrossExplanation,
    runCryptoAnalysis,
    selectedOption,
    timeframe,
  ]);

  const saveCrossToHistory = useCallback(async () => {
    if (
      crossAnalysis.status !== "success" ||
      !crossAnalysis.data ||
      !captureToken ||
      !idempotencyKeyRef.current
    ) return;
    const saveId = ++saveRequestId.current;
    const artifact = crossAnalysis.data;
    const token = captureToken;
    const idempotencyKey = idempotencyKeyRef.current;
    setCrossSaveState("saving");
    try {
      await saveHistoryEntry({
        artifactType: "CROSS_ASSET_ANALYSIS",
        artifact,
        captureToken: token,
        idempotencyKey,
      });
      if (saveRequestId.current !== saveId) return;
      setCrossSaveState("success");
    } catch {
      if (saveRequestId.current !== saveId) return;
      setCrossSaveState("error");
    }
  }, [captureToken, crossAnalysis]);

  return {
    market,
    marketOptions,
    selectedOption,
    isCrypto,
    timeframe,
    timeframeOptions,
    setMarket,
    setTimeframe,
    analysis: isCrypto ? cryptoAnalysis : crossAnalysis,
    cryptoAnalysis,
    crossAnalysis,
    crossExplanation,
    explanation,
    snapshotReplaced,
    runAnalysis,
    runExplanation,
    retryCrossExplanation,
    saveState: isCrypto ? saveState : crossSaveState,
    canSave: isCrypto ? savable !== null : captureToken !== null,
    saveCurrentToHistory: isCrypto
      ? saveCurrentToHistory
      : saveCrossToHistory,
  };
}
