"use client";

import { useEffect, useMemo, useState } from "react";
import { fetchCrossAssetCatalog } from "../../lib/api/client";
import type { CrossAssetCatalogEntry } from "../../lib/contracts/crossAssets";
import { buildMarketOptions } from "../../lib/product/markets";

/** One shared browser projection of the server-owned supervisor catalog. */
export function useMarketCatalog() {
  const [crossAssets, setCrossAssets] = useState<CrossAssetCatalogEntry[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    fetchCrossAssetCatalog(controller.signal)
      .then((catalog) => setCrossAssets(catalog.instruments))
      .catch(() => setCrossAssets([]));
    return () => controller.abort();
  }, []);

  return useMemo(() => buildMarketOptions(crossAssets), [crossAssets]);
}
