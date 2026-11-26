"use client";

import { useEffect, useMemo, useState } from "react";
import { fetchCrossAssetCatalog } from "../../lib/api/client";
import type { CrossAssetCatalogEntry } from "../../lib/contracts/crossAssets";
import { buildMarketOptions } from "../../lib/product/markets";

/** One shared browser projection of the server-owned supervisor catalog. */
export function useMarketCatalog(onStatus?: (status: "ready" | "error") => void) {
  const [crossAssets, setCrossAssets] = useState<CrossAssetCatalogEntry[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    fetchCrossAssetCatalog(controller.signal)
      .then((catalog) => { setCrossAssets(catalog.instruments); onStatus?.("ready"); })
      .catch(() => { if (!controller.signal.aborted) onStatus?.("error"); });
    return () => controller.abort();
  }, [onStatus]);

  return useMemo(() => buildMarketOptions(crossAssets), [crossAssets]);
}
