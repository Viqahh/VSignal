"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import {
  ApiError,
  fetchCrossAssetAnalysis,
  saveHistoryEntry,
  type CaptureToken,
} from "../../lib/api/client";
import type { CrossAssetAnalysis } from "../../lib/contracts/crossAssetAnalysis";
import {
  DEFAULT_MARKET_VALUE,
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
  const [captureToken, setCaptureToken] = useState<CaptureToken>(null);
  const [crossSaveState, setCrossSaveState] = useState<SaveState>("idle");
  const requestId = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  const selectedOption = useMemo(
    () => findMarketOption(marketOptions, market) ?? marketOptions[0],
    [marketOptions, market],
  );
  const isCrypto = isCryptoSelection(selectedOption.selection);
  const timeframe = isCrypto ? cryptoTimeframe : crossTimeframe;
  const timeframeOptions: readonly SupervisorTimeframe[] = isCrypto
    ? SUPPORTED_TIMEFRAMES
    : compatibleTimeframes(selectedOption);

  const resetCross = useCallback(() => {
    controllerRef.current?.abort();
    requestId.current += 1;
    setCrossAnalysis(IDLE);
    setCaptureToken(null);
    setCrossSaveState("idle");
  }, []);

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
    setCaptureToken(null);
    setCrossSaveState("idle");
    try {
      const result = await fetchCrossAssetAnalysis(
        {
          instrument: selectedOption.selection.instrument,
          timeframe:
            timeframe === "DAILY_REFERENCE"
              ? null
              : timeframe === "D1"
                ? "D1"
                : "M15",
          style: timeframe === "M15" ? "DAY_TRADE" : "SWING",
          strategy: "AUTO",
        },
        controller.signal,
      );
      if (requestId.current !== id) return;
      setCaptureToken(result.captureToken);
      setCrossAnalysis({ status: "success", data: result.data, errorCode: null });
    } catch (error) {
      if (isAbortError(error) || requestId.current !== id) return;
      setCrossAnalysis({
        status: "error",
        data: null,
        errorCode: error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR",
      });
    }
  }, [isCrypto, runCryptoAnalysis, selectedOption, timeframe]);

  const saveCrossToHistory = useCallback(async () => {
    if (crossAnalysis.status !== "success" || !crossAnalysis.data || !captureToken) return;
    setCrossSaveState("saving");
    try {
      await saveHistoryEntry({
        artifactType: "CROSS_ASSET_ANALYSIS",
        artifact: crossAnalysis.data,
        captureToken,
        idempotencyKey: crypto.randomUUID(),
      });
      setCrossSaveState("success");
    } catch {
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
    explanation,
    snapshotReplaced,
    runAnalysis,
    runExplanation,
    saveState: isCrypto ? saveState : crossSaveState,
    canSave: isCrypto ? savable !== null : captureToken !== null,
    saveCurrentToHistory: isCrypto
      ? saveCurrentToHistory
      : saveCrossToHistory,
  };
}
