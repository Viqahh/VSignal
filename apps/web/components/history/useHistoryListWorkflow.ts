"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { listHistory, ApiError } from "../../lib/api/client";
import type { HistoryArtifactType, HistoryEntrySummary } from "../../lib/contracts/history";
import type { Symbol, Timeframe } from "../../lib/product/constants";

export interface HistoryListFilters {
  symbol: Symbol | null;
  timeframe: Timeframe | null;
  artifactType: HistoryArtifactType | null;
}

type ListStatus = "loading" | "success" | "error";

/**
 * A5 (D99): keyset-paginated History list state. Changing any filter
 * resets the list and cursor (§57) -- it never merges pages across
 * different filter selections. Every fetch (initial + "Muat lebih
 * banyak") carries a monotonic request id so a stale response can never
 * clobber a newer filter selection's result.
 */
export function useHistoryListWorkflow() {
  const [filters, setFiltersState] = useState<HistoryListFilters>({
    symbol: null,
    timeframe: null,
    artifactType: null,
  });
  const [items, setItems] = useState<HistoryEntrySummary[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  // Already "loading" on first render -- the mount effect below never
  // needs to (and must not) redundantly call `setStatus("loading")`
  // synchronously from within the effect body itself.
  const [status, setStatus] = useState<ListStatus>("loading");
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  const requestId = useRef(0);

  const runFetch = useCallback(async (nextFilters: HistoryListFilters) => {
    const id = ++requestId.current;
    try {
      const response = await listHistory({
        symbol: nextFilters.symbol ?? undefined,
        timeframe: nextFilters.timeframe ?? undefined,
        artifactType: nextFilters.artifactType ?? undefined,
      });
      if (requestId.current !== id) return;
      setItems([...response.items]);
      setNextCursor(response.next_cursor);
      setStatus("success");
      setErrorCode(null);
    } catch (error) {
      if (requestId.current !== id) return;
      setStatus("error");
      setErrorCode(error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR");
    }
  }, []);

  useEffect(() => {
    // Deliberately mount-only fetch-on-load for the History list (there
    // is no "manual trigger" requirement here, unlike Analysis/AI --
    // browsing already-saved history is a plain read). Request-id
    // guarded above, so a result arriving after this effect's own
    // cleanup can never apply stale state; `setFilters` below drives
    // every subsequent refetch explicitly, never this effect again.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void runFetch(filters);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const setFilters = useCallback(
    (next: HistoryListFilters) => {
      // D100 (Finding 3): reset ALL logical list state synchronously,
      // in this event handler, before the new request is even issued --
      // never leave a previous filter's rows/cursor/in-flight
      // "load more" visible or actionable under a new filter selection,
      // whether the new request succeeds, fails, or is still pending.
      // `runFetch`'s own `++requestId.current` (executed synchronously
      // up to its first `await`) also immediately invalidates any
      // still-in-flight `loadMore` for the previous filter, so its
      // `finally` branch's `requestId.current === id` check fails and
      // it can never resurrect `loadingMore` for the new selection.
      setFiltersState(next);
      setItems([]);
      setNextCursor(null);
      setLoadingMore(false);
      setStatus("loading");
      setErrorCode(null);
      void runFetch(next);
    },
    [runFetch],
  );

  const loadMore = useCallback(async () => {
    if (!nextCursor || loadingMore) return;
    const id = ++requestId.current;
    setLoadingMore(true);
    try {
      const response = await listHistory({
        symbol: filters.symbol ?? undefined,
        timeframe: filters.timeframe ?? undefined,
        artifactType: filters.artifactType ?? undefined,
        cursor: nextCursor,
      });
      if (requestId.current !== id) return;
      setItems((current) => [...current, ...response.items]);
      setNextCursor(response.next_cursor);
    } catch (error) {
      if (requestId.current !== id) return;
      setStatus("error");
      setErrorCode(error instanceof ApiError ? error.code : "ENGINE_UPSTREAM_ERROR");
    } finally {
      if (requestId.current === id) setLoadingMore(false);
    }
  }, [filters, nextCursor, loadingMore]);

  return {
    filters,
    setFilters,
    items,
    nextCursor,
    status,
    errorCode,
    loadingMore,
    loadMore,
  };
}
