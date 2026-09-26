"use client";

import { useCallback, useRef, useState } from "react";
import {
  fetchAnalysis,
  fetchAnalysisSnapshotExplanation,
  saveHistoryEntry,
  ApiError,
  type CaptureToken,
} from "../../lib/api/client";
import type { DecisionSupportAnalysis } from "../../lib/contracts/analysis";
import type { PublicExplanationResult, ExplanationHttpResponse } from "../../lib/contracts/explanation";
import type { HistoryEntryDetail } from "../../lib/contracts/history";
import type { Symbol, Timeframe } from "../../lib/product/constants";

export interface AsyncState<T> {
  status: "idle" | "loading" | "success" | "error";
  data: T | null;
  errorCode: string | null;
}

const IDLE: AsyncState<never> = { status: "idle", data: null, errorCode: null };

/** The exact artifact + capture token this exact displayed state can be
 * saved to History as (A5, D99 §52) -- `null` whenever no capture token
 * is available (e.g. engine signing configuration is unavailable) or no
 * savable result exists yet. */
export type SavableArtifact =
  | { type: "ANALYSIS"; artifact: DecisionSupportAnalysis; captureToken: string }
  | { type: "EXPLANATION"; artifact: ExplanationHttpResponse; captureToken: string };

export type SaveState = "idle" | "saving" | "success" | "error";

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function newIdempotencyKey(): string {
  return crypto.randomUUID();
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
 *
 * A5 (D99): also tracks the current savable artifact + capture token
 * pair. A new Analysis, a new Explanation, or a selection change always
 * invalidates the previous savable artifact/idempotency key -- a stale
 * save completion can never mark a newer artifact as saved (§66).
 */
export function useAnalysisWorkflow() {
  const [symbol, setSymbolState] = useState<Symbol>("BTCUSDT" as Symbol);
  const [timeframe, setTimeframeState] = useState<Timeframe>("H1" as Timeframe);

  const [analysis, setAnalysis] = useState<AsyncState<DecisionSupportAnalysis>>(IDLE);
  const [explanation, setExplanation] = useState<AsyncState<PublicExplanationResult>>(IDLE);
  const [snapshotReplaced, setSnapshotReplaced] = useState(false);

  const [savable, setSavable] = useState<SavableArtifact | null>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [savedEntryId, setSavedEntryId] = useState<string | null>(null);

  const analysisRequestId = useRef(0);
  const explanationRequestId = useRef(0);
  const saveRequestId = useRef(0);
  const analysisController = useRef<AbortController | null>(null);
  const explanationController = useRef<AbortController | null>(null);
  const latestAnalysisRef = useRef<DecisionSupportAnalysis | null>(null);
  const explanationTokenRef = useRef<string | null>(null);
  const idempotencyKeyRef = useRef<string | null>(null);

  const invalidateSavable = useCallback(() => {
    saveRequestId.current += 1;
    idempotencyKeyRef.current = null;
    setSavable(null);
    setSaveState("idle");
    setSavedEntryId(null);
  }, []);

  const resetForSelectionChange = useCallback(() => {
    analysisController.current?.abort();
    explanationController.current?.abort();
    analysisRequestId.current += 1;
    explanationRequestId.current += 1;
    latestAnalysisRef.current = null;
    explanationTokenRef.current = null;
    setAnalysis(IDLE);
    setExplanation(IDLE);
    setSnapshotReplaced(false);
    invalidateSavable();
  }, [invalidateSavable]);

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

  const applySavable = useCallback((next: SavableArtifact | null) => {
    invalidateSavable();
    if (next !== null) {
      idempotencyKeyRef.current = newIdempotencyKey();
      setSavable(next);
    }
  }, [invalidateSavable]);

  const requestExplanation = useCallback(async (
    artifact: DecisionSupportAnalysis,
    token: string,
    analysisId: number,
  ) => {
    explanationController.current?.abort();
    const controller = new AbortController();
    explanationController.current = controller;
    const requestId = ++explanationRequestId.current;
    setExplanation({ status: "loading", data: null, errorCode: null });
    try {
      const { data: result, captureToken } = await fetchAnalysisSnapshotExplanation(
        artifact,
        token,
        controller.signal,
      );
      if (
        explanationRequestId.current !== requestId ||
        analysisRequestId.current !== analysisId
      ) return;
      setExplanation({ status: "success", data: result.ai_explanation, errorCode: null });
      applySavable(
        captureToken ? { type: "EXPLANATION", artifact: result, captureToken } : null,
      );
    } catch (error) {
      if (isAbortError(error) || explanationRequestId.current !== requestId) return;
      const code = error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR";
      setExplanation({ status: "error", data: null, errorCode: code });
    }
  }, [applySavable]);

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
    invalidateSavable();

    try {
      const { data, captureToken, explanationToken } = await fetchAnalysis(
        symbol,
        timeframe,
        controller.signal,
      );
      if (analysisRequestId.current !== requestId) return;
      latestAnalysisRef.current = data;
      explanationTokenRef.current = explanationToken ?? null;
      setAnalysis({ status: "success", data, errorCode: null });
      applySavable(
        captureToken ? { type: "ANALYSIS", artifact: data, captureToken } : null,
      );
      if (explanationToken) {
        void requestExplanation(data, explanationToken, requestId);
      } else {
        setExplanation({ status: "error", data: null, errorCode: "ENGINE_UPSTREAM_ERROR" });
      }
    } catch (error) {
      if (isAbortError(error)) return;
      if (analysisRequestId.current !== requestId) return;
      const code = error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR";
      setAnalysis({ status: "error", data: null, errorCode: code });
    }
  }, [symbol, timeframe, applySavable, invalidateSavable, requestExplanation]);

  const runExplanation = useCallback(async () => {
    const artifact = latestAnalysisRef.current;
    const token = explanationTokenRef.current;
    if (!artifact || !token) return;
    await requestExplanation(artifact, token, analysisRequestId.current);
  }, [requestExplanation]);

  const saveCurrentToHistory = useCallback(async (): Promise<HistoryEntryDetail | null> => {
    if (!savable || !idempotencyKeyRef.current) return null;
    const requestId = ++saveRequestId.current;
    const idempotencyKey = idempotencyKeyRef.current;
    const artifactType = savable.type;
    const artifact = savable.artifact;
    const captureToken: CaptureToken = savable.captureToken;

    setSaveState("saving");
    try {
      const entry = await saveHistoryEntry({
        artifactType,
        artifact,
        captureToken: captureToken as string,
        idempotencyKey,
      });
      if (saveRequestId.current !== requestId) return null;
      setSaveState("success");
      setSavedEntryId(entry.id);
      return entry;
    } catch {
      if (saveRequestId.current !== requestId) return null;
      setSaveState("error");
      return null;
    }
  }, [savable]);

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
    savable,
    saveState,
    savedEntryId,
    saveCurrentToHistory,
  };
}
