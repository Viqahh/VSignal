"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import {
  ApiError,
  fetchAnalysisV3Snapshot,
  fetchAnalysisV3SnapshotExplanation,
  fetchCrossAssetDeterministicAnalysis,
  fetchCrossAssetSnapshotExplanation,
  saveHistoryEntry,
  type CaptureToken,
} from "../../lib/api/client";
import type { DecisionSupportAnalysisV3 } from "../../lib/contracts/analysisV3";
import type { PublicExplanationResult } from "../../lib/contracts/explanation";
import type { CrossAssetAnalysis } from "../../lib/contracts/crossAssetAnalysis";
import {
  automaticStyle,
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
    }
  | { kind: "CROSS_ASSET"; analysis: CrossAssetAnalysis };

export type SaveState = "idle" | "saving" | "success" | "error";

const IDLE: AsyncState<never> = { status: "idle", data: null, errorCode: null };

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

/**
 * The canonical v3 analysis workflow, shared by `/signal-ai` and `/`.
 *
 * `/signal-ai` exposes trading style and strategy family as controls;
 * `/` deliberately does not, so it passes `autoStyle` and the trading
 * style is derived from the selected timeframe here -- in the one place
 * that also resolves the timeframe. Both surfaces therefore send the
 * same request for the same selection instead of each deriving it.
 */
export function useSignalAiWorkflow({ autoStyle = false }: { autoStyle?: boolean } = {}) {
  const [market, setMarketState] = useState<string>(DEFAULT_MARKET_VALUE);
  const [timeframe, setTimeframeState] =
    useState<SupervisorTimeframe>(DEFAULT_V3_TIMEFRAME);
  const [tradingStyle, setTradingStyleState] =
    useState<TradingStyle>(DEFAULT_TRADING_STYLE);
  const [strategyFamily, setStrategyFamilyState] =
    useState<StrategyFamily>(DEFAULT_STRATEGY_FAMILY);
  const [analysis, setAnalysis] = useState<AsyncState<SignalAiResult>>(IDLE);
  const [explanation, setExplanation] = useState<AsyncState<PublicExplanationResult | null>>(IDLE);
  const [captureToken, setCaptureToken] = useState<CaptureToken>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const requestId = useRef(0);
  const explanationRequestId = useRef(0);
  const saveRequestId = useRef(0);
  const idempotencyKeyRef = useRef<string | null>(null);
  const captureTokenRef = useRef<CaptureToken>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const explanationControllerRef = useRef<AbortController | null>(null);
  const explanationArtifactRef = useRef<SignalAiResult | null>(null);
  const explanationTokenRef = useRef<string | null>(null);

  const [catalogStatus, setCatalogStatus] = useState<"loading" | "ready" | "error">("loading");
  const marketOptions = useMarketCatalog(setCatalogStatus);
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
    captureTokenRef.current = null;
    setCaptureToken(null);
    setSaveState("idle");
  }, []);

  const resetForSelectionChange = useCallback(() => {
    controllerRef.current?.abort();
    explanationControllerRef.current?.abort();
    requestId.current += 1;
    explanationRequestId.current += 1;
    explanationArtifactRef.current = null;
    explanationTokenRef.current = null;
    setAnalysis(IDLE);
    setExplanation(IDLE);
    invalidateSave();
  }, [invalidateSave]);

  const setMarket = useCallback(
    (next: string) => {
      const option = findMarketOption(marketOptions, next);
      if (!option) return;
      // Keep the current interval when the new market also verifies it,
      // so switching market does not silently re-point the request at a
      // different timeframe than the one on screen.
      const supported = compatibleTimeframes(option);
      const nextTimeframe = supported.includes(timeframe)
        ? timeframe
        : supported[0] ?? DEFAULT_V3_TIMEFRAME;
      const nextStyles = compatibleStyles(option, nextTimeframe);
      const nextStrategies = compatibleStrategies(option, nextTimeframe);
      setMarketState(next);
      setTimeframeState(nextTimeframe);
      if (autoStyle) setTradingStyleState(automaticStyle(nextTimeframe));
      else if (!nextStyles.includes(tradingStyle)) setTradingStyleState(nextStyles[0]);
      if (!nextStrategies.includes(strategyFamily)) setStrategyFamilyState(nextStrategies[0]);
      resetForSelectionChange();
    },
    [autoStyle, marketOptions, resetForSelectionChange, strategyFamily, timeframe, tradingStyle],
  );

  const setTimeframe = useCallback(
    (next: SupervisorTimeframe) => {
      const nextStyles = compatibleStyles(selectedOption, next);
      const nextStrategies = compatibleStrategies(selectedOption, next);
      setTimeframeState(next);
      if (autoStyle) setTradingStyleState(automaticStyle(next));
      else if (!nextStyles.includes(tradingStyle)) setTradingStyleState(nextStyles[0]);
      if (!nextStrategies.includes(strategyFamily)) setStrategyFamilyState(nextStrategies[0]);
      resetForSelectionChange();
    },
    [autoStyle, resetForSelectionChange, selectedOption, strategyFamily, tradingStyle],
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

  const requestExplanation = useCallback(async (
    artifact: SignalAiResult,
    token: string,
    analysisId: number,
  ) => {
    explanationControllerRef.current?.abort();
    const controller = new AbortController();
    explanationControllerRef.current = controller;
    const explanationId = ++explanationRequestId.current;
    setExplanation({ status: "loading", data: null, errorCode: null });
    try {
      if (artifact.kind === "CRYPTO") {
        const result = await fetchAnalysisV3SnapshotExplanation(
          artifact.analysis,
          token,
          controller.signal,
        );
        if (requestId.current !== analysisId || explanationRequestId.current !== explanationId) return;
        setExplanation({ status: "success", data: result.data.ai_explanation, errorCode: null });
        if (captureTokenRef.current === null && result.captureToken) {
          idempotencyKeyRef.current = crypto.randomUUID();
          captureTokenRef.current = result.captureToken;
          setCaptureToken(result.captureToken);
        }
      } else {
        const result = await fetchCrossAssetSnapshotExplanation(
          artifact.analysis,
          token,
          controller.signal,
        );
        if (requestId.current !== analysisId || explanationRequestId.current !== explanationId) return;
        const finalResult: SignalAiResult = { kind: "CROSS_ASSET", analysis: result.data };
        setAnalysis({ status: "success", data: finalResult, errorCode: null });
        setExplanation({ status: "success", data: null, errorCode: null });
        saveRequestId.current += 1;
        idempotencyKeyRef.current = result.captureToken ? crypto.randomUUID() : null;
        captureTokenRef.current = result.captureToken;
        setCaptureToken(result.captureToken);
        setSaveState("idle");
      }
    } catch (error) {
      if (isAbortError(error) || explanationRequestId.current !== explanationId) return;
      setExplanation({
        status: "error",
        data: null,
        errorCode: error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR",
      });
    }
  }, []);

  const retryExplanation = useCallback(async () => {
    if (!explanationArtifactRef.current || !explanationTokenRef.current) return;
    await requestExplanation(
      explanationArtifactRef.current,
      explanationTokenRef.current,
      requestId.current,
    );
  }, [requestExplanation]);

  const runAnalysis = useCallback(async () => {
    if (!selectedOption.analyzable) return;
    controllerRef.current?.abort();
    explanationControllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const id = ++requestId.current;
    setAnalysis({ status: "loading", data: null, errorCode: null });
    setExplanation(IDLE);
    invalidateSave();
    try {
      if (isCryptoSelection(selection)) {
        if (!isV3Timeframe(timeframe)) return;
        const result = await fetchAnalysisV3Snapshot(
          { symbol: selection.symbol, timeframe, tradingStyle, strategyFamily },
          controller.signal,
        );
        if (requestId.current !== id) return;
        const deterministic: SignalAiResult = {
          kind: "CRYPTO",
          analysis: result.data,
        };
        explanationArtifactRef.current = deterministic;
        explanationTokenRef.current = result.explanationToken;
        setAnalysis({
          status: "success",
          data: deterministic,
          errorCode: null,
        });
        idempotencyKeyRef.current = result.captureToken ? crypto.randomUUID() : null;
        captureTokenRef.current = result.captureToken;
        setCaptureToken(result.captureToken);
        if (result.explanationToken) {
          void requestExplanation(deterministic, result.explanationToken, id);
        } else {
          setExplanation({ status: "error", data: null, errorCode: "ENGINE_UPSTREAM_ERROR" });
        }
      } else {
        const crossTimeframe = timeframe === "DAILY_REFERENCE" ? null : timeframe;
        const result = await fetchCrossAssetDeterministicAnalysis(
          {
            instrument: selection.instrument,
            timeframe: crossTimeframe,
            style: tradingStyle,
            strategy: strategyFamily,
          },
          controller.signal,
        );
        if (requestId.current !== id) return;
        const deterministic: SignalAiResult = { kind: "CROSS_ASSET", analysis: result.data };
        explanationArtifactRef.current = deterministic;
        explanationTokenRef.current = result.explanationToken;
        setAnalysis({
          status: "success",
          data: deterministic,
          errorCode: null,
        });
        if (result.explanationToken) {
          void requestExplanation(deterministic, result.explanationToken, id);
        } else {
          setExplanation({ status: "error", data: null, errorCode: "ENGINE_UPSTREAM_ERROR" });
        }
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
    requestExplanation,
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
    catalogStatus,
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
    explanation,
    retryExplanation,
    runAnalysis,
    saveState,
    canSave: captureToken !== null,
    saveToHistory,
  };
}
