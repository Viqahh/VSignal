"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  fetchAnalysisV3,
  fetchCrossAssetAnalysis,
  fetchCrossAssetCatalog,
  saveHistoryEntry,
  type CaptureToken,
} from "../../lib/api/client";
import type { DecisionSupportAnalysisV3 } from "../../lib/contracts/analysisV3";
import type { CrossAssetAnalysis } from "../../lib/contracts/crossAssetAnalysis";
import type { CrossAssetCatalogEntry } from "../../lib/contracts/crossAssets";
import {
  buildMarketOptions,
  compatibleStrategies,
  compatibleStyles,
  compatibleTimeframes,
  DEFAULT_MARKET_VALUE,
  findMarketOption,
  isCryptoSelection,
  type SupervisorTimeframe,
} from "../../lib/product/markets";
import {
  DEFAULT_STRATEGY_FAMILY,
  DEFAULT_TRADING_STYLE,
  DEFAULT_V3_TIMEFRAME,
  isV3Timeframe,
  type StrategyFamily,
  type TradingStyle,
} from "../../lib/product/v3Constants";

export interface AsyncState<T> {
  status: "idle" | "loading" | "success" | "error";
  data: T | null;
  errorCode: string | null;
}

export type SignalAiResult =
  | { kind: "CRYPTO"; analysis: DecisionSupportAnalysisV3 }
  | { kind: "CROSS_ASSET"; analysis: CrossAssetAnalysis };

export type SaveState = "idle" | "saving" | "success" | "error";

const IDLE: AsyncState<never> = { status: "idle", data: null, errorCode: null };

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function useSignalAiWorkflow() {
  const [market, setMarketState] = useState<string>(DEFAULT_MARKET_VALUE);
  const [crossAssets, setCrossAssets] = useState<CrossAssetCatalogEntry[]>([]);
  const [timeframe, setTimeframeState] =
    useState<SupervisorTimeframe>(DEFAULT_V3_TIMEFRAME);
  const [tradingStyle, setTradingStyleState] =
    useState<TradingStyle>(DEFAULT_TRADING_STYLE);
  const [strategyFamily, setStrategyFamilyState] =
    useState<StrategyFamily>(DEFAULT_STRATEGY_FAMILY);
  const [analysis, setAnalysis] = useState<AsyncState<SignalAiResult>>(IDLE);
  const [captureToken, setCaptureToken] = useState<CaptureToken>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const requestId = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  const marketOptions = useMemo(() => buildMarketOptions(crossAssets), [crossAssets]);
  const selectedOption = useMemo(
    () => findMarketOption(marketOptions, market) ?? marketOptions[0],
    [marketOptions, market],
  );
  const selection = selectedOption.selection;
  const isCrypto = isCryptoSelection(selection);
  const timeframeOptions = compatibleTimeframes(selectedOption);
  const styleOptions = compatibleStyles(selectedOption, timeframe);
  const strategyOptions = compatibleStrategies(selectedOption, timeframe);

  const resetForSelectionChange = useCallback(() => {
    controllerRef.current?.abort();
    requestId.current += 1;
    setAnalysis(IDLE);
    setCaptureToken(null);
    setSaveState("idle");
  }, []);

  const setMarket = useCallback(
    (next: string) => {
      const option = findMarketOption(marketOptions, next);
      if (!option) return;
      const nextTimeframe = compatibleTimeframes(option)[0] ?? DEFAULT_V3_TIMEFRAME;
      const nextStyles = compatibleStyles(option, nextTimeframe);
      const nextStrategies = compatibleStrategies(option, nextTimeframe);
      setMarketState(next);
      setTimeframeState(nextTimeframe);
      if (!nextStyles.includes(tradingStyle)) setTradingStyleState(nextStyles[0]);
      if (!nextStrategies.includes(strategyFamily)) setStrategyFamilyState(nextStrategies[0]);
      resetForSelectionChange();
    },
    [marketOptions, resetForSelectionChange, strategyFamily, tradingStyle],
  );

  const setTimeframe = useCallback(
    (next: SupervisorTimeframe) => {
      const nextStyles = compatibleStyles(selectedOption, next);
      const nextStrategies = compatibleStrategies(selectedOption, next);
      setTimeframeState(next);
      if (!nextStyles.includes(tradingStyle)) setTradingStyleState(nextStyles[0]);
      if (!nextStrategies.includes(strategyFamily)) setStrategyFamilyState(nextStrategies[0]);
      resetForSelectionChange();
    },
    [resetForSelectionChange, selectedOption, strategyFamily, tradingStyle],
  );

  const setTradingStyle = useCallback(
    (next: TradingStyle) => {
      setTradingStyleState(next);
      resetForSelectionChange();
    },
    [resetForSelectionChange],
  );
  const setStrategyFamily = useCallback(
    (next: StrategyFamily) => {
      setStrategyFamilyState(next);
      resetForSelectionChange();
    },
    [resetForSelectionChange],
  );

  useEffect(() => {
    const controller = new AbortController();
    fetchCrossAssetCatalog(controller.signal)
      .then((catalog) => setCrossAssets(catalog.instruments))
      .catch(() => setCrossAssets([]));
    return () => controller.abort();
  }, []);

  const runAnalysis = useCallback(async () => {
    if (!selectedOption.analyzable) return;
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const id = ++requestId.current;
    setAnalysis({ status: "loading", data: null, errorCode: null });
    setCaptureToken(null);
    setSaveState("idle");
    try {
      if (isCryptoSelection(selection)) {
        if (!isV3Timeframe(timeframe)) return;
        const data = await fetchAnalysisV3(
          { symbol: selection.symbol, timeframe, tradingStyle, strategyFamily },
          controller.signal,
        );
        if (requestId.current !== id) return;
        setAnalysis({
          status: "success",
          data: { kind: "CRYPTO", analysis: data },
          errorCode: null,
        });
      } else {
        const crossTimeframe =
          timeframe === "M15" || timeframe === "D1" ? timeframe : null;
        const result = await fetchCrossAssetAnalysis(
          {
            instrument: selection.instrument,
            timeframe: crossTimeframe,
            style: tradingStyle,
            strategy: strategyFamily,
          },
          controller.signal,
        );
        if (requestId.current !== id) return;
        setCaptureToken(result.captureToken);
        setAnalysis({
          status: "success",
          data: { kind: "CROSS_ASSET", analysis: result.data },
          errorCode: null,
        });
      }
    } catch (error) {
      if (isAbortError(error) || requestId.current !== id) return;
      setAnalysis({
        status: "error",
        data: null,
        errorCode: error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR",
      });
    }
  }, [selectedOption.analyzable, selection, timeframe, tradingStyle, strategyFamily]);

  const saveToHistory = useCallback(async () => {
    if (
      analysis.status !== "success" ||
      analysis.data?.kind !== "CROSS_ASSET" ||
      captureToken === null ||
      saveState === "saving" ||
      saveState === "success"
    ) {
      return;
    }
    setSaveState("saving");
    try {
      await saveHistoryEntry({
        artifactType: "CROSS_ASSET_ANALYSIS",
        artifact: analysis.data.analysis,
        captureToken,
        idempotencyKey: crypto.randomUUID(),
      });
      setSaveState("success");
    } catch {
      setSaveState("error");
    }
  }, [analysis, captureToken, saveState]);

  return {
    market,
    marketOptions,
    selectedOption,
    isCrypto,
    timeframe,
    timeframeOptions,
    tradingStyle,
    styleOptions,
    strategyFamily,
    strategyOptions,
    setMarket,
    setTimeframe,
    setTradingStyle,
    setStrategyFamily,
    analysis,
    runAnalysis,
    saveState,
    canSave: captureToken !== null,
    saveToHistory,
  };
}
