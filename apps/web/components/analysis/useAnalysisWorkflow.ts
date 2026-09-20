"use client";

import { useCallback, useRef, useState } from "react";
import { fetchAnalysis, fetchExplanation, ApiError } from "../../lib/api/client";
import type { DecisionSupportAnalysis } from "../../lib/contracts/analysis";
import type { PublicExplanationResult } from "../../lib/contracts/explanation";
import type { Symbol, Timeframe } from "../../lib/product/constants";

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
 * Race-safe analysis + explanation workflow state.
 *
 * Every request carries a monotonically increasing request ID; a
 * response is only applied to state if its ID still matches the latest
 * request for that resource -- so if the user changes symbol/timeframe
 * (or re-triggers Explanation) before an earlier request resolves, the
 * stale response can never overwrite the current view. Every in-flight
 * request is also aborted via `AbortController` on symbol/timeframe
 * change, and an `AbortError` never surfaces as a user-visible error.
 */
export function useAnalysisWorkflow() {
  const [symbol, setSymbolState] = useState<Symbol>("BTCUSDT" as Symbol);
  const [timeframe, setTimeframeState] = useState<Timeframe>("H1" as Timeframe);

  const [analysis, setAnalysis] = useState<AsyncState<DecisionSupportAnalysis>>(IDLE);
  const [explanation, setExplanation] = useState<AsyncState<PublicExplanationResult>>(IDLE);
  const [snapshotReplaced, setSnapshotReplaced] = useState(false);

  const analysisRequestId = useRef(0);
  const explanationRequestId = useRef(0);
  const analysisController = useRef<AbortController | null>(null);
  const explanationController = useRef<AbortController | null>(null);
  const latestAnalysisRef = useRef<DecisionSupportAnalysis | null>(null);

  const resetForSelectionChange = useCallback(() => {
    analysisController.current?.abort();
    explanationController.current?.abort();
    analysisRequestId.current += 1;
    explanationRequestId.current += 1;
    latestAnalysisRef.current = null;
    setAnalysis(IDLE);
    setExplanation(IDLE);
    setSnapshotReplaced(false);
  }, []);

  const setSymbol = useCallback(
    (next: Symbol) => {
      setSymbolState(next);
      resetForSelectionChange();
    },
    [resetForSelectionChange],
  );

  const setTimeframe = useCallback(
    (next: Timeframe) => {
      setTimeframeState(next);
      resetForSelectionChange();
    },
    [resetForSelectionChange],
  );

  const runAnalysis = useCallback(async () => {
    analysisController.current?.abort();
    explanationController.current?.abort();
    const controller = new AbortController();
    analysisController.current = controller;
    const requestId = ++analysisRequestId.current;
    explanationRequestId.current += 1;

    setAnalysis({ status: "loading", data: null, errorCode: null });
    setExplanation(IDLE);
    setSnapshotReplaced(false);

    try {
      const data = await fetchAnalysis(symbol, timeframe, controller.signal);
      if (analysisRequestId.current !== requestId) return;
      latestAnalysisRef.current = data;
      setAnalysis({ status: "success", data, errorCode: null });
    } catch (error) {
      if (isAbortError(error)) return;
      if (analysisRequestId.current !== requestId) return;
      const code = error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR";
      setAnalysis({ status: "error", data: null, errorCode: code });
    }
  }, [symbol, timeframe]);

  const runExplanation = useCallback(async () => {
    explanationController.current?.abort();
    const controller = new AbortController();
    explanationController.current = controller;
    const requestId = ++explanationRequestId.current;

    setExplanation({ status: "loading", data: null, errorCode: null });

    try {
      const response = await fetchExplanation(symbol, timeframe, controller.signal);
      if (explanationRequestId.current !== requestId) return;

      // The Explanation endpoint recomputes analysis server-side; its
      // response.analysis is the authoritative snapshot the AI actually
      // explained (see docs/A4_PRODUCT_FRONTEND.md). Always replace the
      // displayed deterministic analysis with it, even if AI status is
      // non-AVAILABLE, before pairing/displaying the AI result.
      const previous = latestAnalysisRef.current;
      const changed =
        previous !== null &&
        (previous.risk_scenario.reference_entry !== response.analysis.risk_scenario.reference_entry ||
          previous.market_overview.market_data_as_of !== response.analysis.market_overview.market_data_as_of);

      latestAnalysisRef.current = response.analysis;
      setSnapshotReplaced(changed);
      setAnalysis({ status: "success", data: response.analysis, errorCode: null });
      setExplanation({ status: "success", data: response.ai_explanation, errorCode: null });
    } catch (error) {
      if (isAbortError(error)) return;
      if (explanationRequestId.current !== requestId) return;
      const code = error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR";
      setExplanation({ status: "error", data: null, errorCode: code });
    }
  }, [symbol, timeframe]);

  return {
    symbol,
    timeframe,
    setSymbol,
    setTimeframe,
    analysis,
    explanation,
    snapshotReplaced,
    runAnalysis,
    runExplanation,
  };
}
