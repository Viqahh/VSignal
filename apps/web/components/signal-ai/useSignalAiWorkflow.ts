"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import {
  ApiError,
  fetchExplanationV3,
  fetchCrossAssetAnalysis,
  saveHistoryEntry,
  type CaptureToken,
} from "../../lib/api/client";
import type { DecisionSupportAnalysisV3 } from "../../lib/contracts/analysisV3";
import type { PublicExplanationResult } from "../../lib/contracts/explanation";
import type { CrossAssetAnalysis } from "../../lib/contracts/crossAssetAnalysis";
import {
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
import { useMarketCatalog } from "../markets/useMarketCatalog";

export interface AsyncState<T> {
  status: "idle" | "loading" | "success" | "error";
  data: T | null;
  errorCode: string | null;
}

export type SignalAiResult =
  | {
      kind: "CRYPTO";
      analysis: DecisionSupportAnalysisV3;
      explanation: PublicExplanationResult;
    }
  | { kind: "CROSS_ASSET"; analysis: CrossAssetAnalysis };

export type SaveState = "idle" | "saving" | "success" | "error";

const IDLE: AsyncState<never> = { status: "idle", data: null, errorCode: null };

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function useSignalAiWorkflow() {
  const [market, setMarketState] = useState<string>(DEFAULT_MARKET_VALUE);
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
  const saveRequestId = useRef(0);
  const idempotencyKeyRef = useRef<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  const marketOptions = useMarketCatalog();
  const selectedOption = useMemo(
    () => findMarketOption(marketOptions, market) ?? marketOptions[0],
    [marketOptions, market],
  );
  const selection = selectedOption.selection;
  const isCrypto = isCryptoSelection(selection);
  const timeframeOptions = compatibleTimeframes(selectedOption);
  const styleOptions = compatibleStyles(selectedOption, timeframe);
  const strategyOptions = compatibleStrategies(selectedOption, timeframe);

  const invalidateSave = useCallback(() => {
    saveRequestId.current += 1;
    idempotencyKeyRef.current = null;
    setCaptureToken(null);
    setSaveState("idle");
  }, []);

  const resetForSelectionChange = useCallback(() => {
    controllerRef.current?.abort();
    requestId.current += 1;
    setAnalysis(IDLE);
    invalidateSave();
  }, [invalidateSave]);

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

  const runAnalysis = useCallback(async () => {
    if (!selectedOption.analyzable) return;
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const id = ++requestId.current;
    setAnalysis({ status: "loading", data: null, errorCode: null });
    invalidateSave();
    try {
      if (isCryptoSelection(selection)) {
        if (!isV3Timeframe(timeframe)) return;
        const result = await fetchExplanationV3(
          { symbol: selection.symbol, timeframe, tradingStyle, strategyFamily },
          controller.signal,
        );
        if (requestId.current !== id) return;
        setAnalysis({
          status: "success",
          data: {
            kind: "CRYPTO",
            analysis: result.data.analysis,
            explanation: result.data.ai_explanation,
          },
          errorCode: null,
        });
        idempotencyKeyRef.current = result.captureToken ? crypto.randomUUID() : null;
        setCaptureToken(result.captureToken);
      } else {
        const crossTimeframe = timeframe === "DAILY_REFERENCE" ? null : timeframe;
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
        idempotencyKeyRef.current = result.captureToken ? crypto.randomUUID() : null;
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
  }, [
    invalidateSave,
    selectedOption.analyzable,
    selection,
    timeframe,
    tradingStyle,
    strategyFamily,
  ]);

  const saveToHistory = useCallback(async () => {
    if (
      analysis.status !== "success" ||
      analysis.data === null ||
      captureToken === null ||
      idempotencyKeyRef.current === null ||
      saveState === "saving" ||
      saveState === "success"
    ) {
      return;
    }
    const saveId = ++saveRequestId.current;
    const artifact = analysis.data.analysis;
    const token = captureToken;
    const idempotencyKey = idempotencyKeyRef.current;
    setSaveState("saving");
    try {
      await saveHistoryEntry({
        artifactType:
          analysis.data.kind === "CRYPTO" ? "ANALYSIS_V3" : "CROSS_ASSET_ANALYSIS",
        artifact,
        captureToken: token,
        idempotencyKey,
      });
      if (saveRequestId.current !== saveId) return;
      setSaveState("success");
    } catch {
      if (saveRequestId.current !== saveId) return;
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
