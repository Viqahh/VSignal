"use client";

import { StateCard } from "../ui/StateCard";
import {
  CROSS_ASSET_CALIBRATION_NOTICE,
  CROSS_ASSET_DATA_STATUS_DETAIL,
  CROSS_ASSET_DATA_STATUS_LABEL,
} from "../../lib/product/crossAssetCopy";
import { capabilityLabel, type MarketOption } from "../../lib/product/markets";

/**
 * What the supervisor sees when a cross-asset instrument is selected.
 *
 * Deliberately absent: any price, any BUY/SELL direction, any entry, stop
 * loss or take profit, and any win rate, accuracy or Signal Coverage
 * figure. None of those exist for these instruments, so none is shown --
 * not even as a placeholder dash that could be read as a value.
 *
 * Also deliberately absent: the words "coming soon". The instrument is
 * part of the official market universe today; what is pending is the
 * signal calibration and, for some instruments, the data integration.
 *
 * D159 adds one capability sentence, sourced from the server catalog's
 * *verified* capabilities. It never triggers a provider request, and it
 * never shows a price -- a capability is "what data exists", not the
 * data.
 */
export function CrossAssetNotice({ option }: { option: MarketOption }) {
  return (
    <div data-testid="cross-asset-notice">
      <StateCard
        title={`${option.label} — kalibrasi sinyal`}
        body={CROSS_ASSET_CALIBRATION_NOTICE}
      />
      <section className="vs-card" aria-label="Status penyedia data">
        <div className="vs-stat">
          <span className="vs-stat__label">Status penyedia data</span>
          <span
            className="vs-data-status"
            data-status={option.dataStatus}
            data-testid="cross-asset-data-status"
          >
            {CROSS_ASSET_DATA_STATUS_LABEL[option.dataStatus]}
          </span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Kapabilitas data terverifikasi</span>
          <span
            className="vs-data-status"
            data-status={
              option.capabilities.length > 0
                ? "PROVIDER_CONFIGURED"
                : "PROVIDER_NOT_AVAILABLE"
            }
            data-testid="cross-asset-capability"
          >
            {capabilityLabel(option.capabilities)}
          </span>
        </div>
        <p className="vs-meta">
          {CROSS_ASSET_DATA_STATUS_DETAIL[option.dataStatus]}
        </p>
      </section>
    </div>
  );
}
