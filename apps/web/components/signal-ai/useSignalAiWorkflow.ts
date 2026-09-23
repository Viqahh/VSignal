"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, fetchAnalysisV3, fetchCrossAssetCatalog } from "../../lib/api/client";
import type { DecisionSupportAnalysisV3 } from "../../lib/contracts/analysisV3";
import type { CrossAssetCatalogEntry } from "../../lib/contracts/crossAssets";
import {
  buildMarketOptions,
  DEFAULT_MARKET_VALUE,
  findMarketOption,
  isCryptoSelection,
  type MarketOption,
} from "../../lib/product/markets";
import {
  DEFAULT_STRATEGY_FAMILY,
  DEFAULT_TRADING_STYLE,
  DEFAULT_V3_TIMEFRAME,
  type StrategyFamily,
  type TradingStyle,
  type V3Timeframe,
} from "../../lib/product/v3Constants";

export interface AsyncState<T> {
  status: "idle" | "loading" | "success" | "error";
  data: T | null;
  errorCode: string | null;
}

const IDLE: AsyncState<never> = { status: "idle", data: null, errorCode: null };

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

/**
 * Race-safe v3 multi-strategy analysis workflow (A9C, D128).
 *
 * Mirrors the accepted A4 race-safety discipline exactly: every request
 * carries a monotonically increasing request ID and its own
 * `AbortController`. A response is applied only if its ID still matches
 * the latest request, so a slow earlier response can never overwrite a
 * newer selection's result; any in-flight request is aborted the moment
 * *any* of the four selections changes, and an `AbortError` never
 * surfaces as a user-visible error.
 *
 * Changing symbol, timeframe, trading style, or strategy family also
 * clears the displayed result immediately -- stale output is never shown
 * next to a newer selection.
 */
export function useSignalAiWorkflow() {
  const [market, setMarketState] = useState<string>(DEFAULT_MARKET_VALUE);
  const [crossAssets, setCrossAssets] = useState<CrossAssetCatalogEntry[]>([]);
  const [timeframe, setTimeframeState] = useState<V3Timeframe>(DEFAULT_V3_TIMEFRAME);
  const [tradingStyle, setTradingStyleState] = useState<TradingStyle>(DEFAULT_TRADING_STYLE);
  const [strategyFamily, setStrategyFamilyState] =
    useState<StrategyFamily>(DEFAULT_STRATEGY_FAMILY);

  const [analysis, setAnalysis] = useState<AsyncState<DecisionSupportAnalysisV3>>(IDLE);

  const requestId = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  const resetForSelectionChange = useCallback(() => {
    controllerRef.current?.abort();
    requestId.current += 1;
    setAnalysis(IDLE);
  }, []);

  const setMarket = useCallback(
    (next: string) => {
      setMarketState(next);
      resetForSelectionChange();
    },
    [resetForSelectionChange],
  );

  const setTimeframe = useCallback(
    (next: V3Timeframe) => {
      setTimeframeState(next);
      resetForSelectionChange();
    },
    [resetForSelectionChange],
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

  const marketOptions: MarketOption[] = useMemo(
    () => buildMarketOptions(crossAssets),
    [crossAssets],
  );
  const selectedOption = useMemo(
    () => findMarketOption(marketOptions, market) ?? marketOptions[0],
    [marketOptions, market],
  );
  const selection = selectedOption.selection;
  const isCrypto = isCryptoSelection(selection);

  /**
   * The cross-asset catalog is loaded once. A failure is not an error
   * state for the page: the crypto groups stay fully usable and the
   * cross-asset groups simply do not appear, which is honest -- it never
   * invents an instrument list the server did not return.
   */
  useEffect(() => {
    const controller = new AbortController();
    fetchCrossAssetCatalog(controller.signal)
      .then((catalog) => setCrossAssets(catalog.instruments))
      .catch(() => setCrossAssets([]));
    return () => controller.abort();
  }, []);

  const runAnalysis = useCallback(async () => {
    /**
     * The one runtime gate. A cross-asset instrument must never reach the
     * accepted crypto-only v3 semantics: its strategy thresholds and risk
     * calibration were validated on crypto data alone, so running them on
     * FX, metals, energy or an index would produce an unvalidated signal
     * wearing a validated signal's clothes.
     */
    if (!isCryptoSelection(selection)) return;

    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const id = ++requestId.current;

    setAnalysis({ status: "loading", data: null, errorCode: null });

    try {
      const data = await fetchAnalysisV3(
        { symbol: selection.symbol, timeframe, tradingStyle, strategyFamily },
        controller.signal,
      );
      if (requestId.current !== id) return;
      setAnalysis({ status: "success", data, errorCode: null });
    } catch (error) {
      if (isAbortError(error)) return;
      if (requestId.current !== id) return;
      const code = error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR";
      setAnalysis({ status: "error", data: null, errorCode: code });
    }
  }, [selection, timeframe, tradingStyle, strategyFamily]);

  return {
    market,
    marketOptions,
    selectedOption,
    selection,
    isCrypto,
    timeframe,
    tradingStyle,
    strategyFamily,
    setMarket,
    setTimeframe,
    setTradingStyle,
    setStrategyFamily,
    analysis,
    runAnalysis,
  };
}
