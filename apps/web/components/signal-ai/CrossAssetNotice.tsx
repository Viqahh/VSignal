"use client";

import { StateCard } from "../ui/StateCard";
import {
  CROSS_ASSET_CALIBRATION_NOTICE,
  crossAssetProviderStatusDetail,
  crossAssetProviderStatusLabel,
} from "../../lib/product/crossAssetCopy";
import { capabilityLabel, type MarketOption } from "../../lib/product/markets";

/**
 * What the supervisor sees when a cross-asset instrument is selected.
 *
 * This notice owns capability/provider status, not analysis output. For an
 * unsupported instrument it also explains why Analyze is disabled; supported
 * results render through ``CrossAssetResultView``.
 *
 * Also deliberately absent: the words "coming soon". The instrument is
 * part of the official market universe today.
 *
 * D159 adds one capability sentence, sourced from the server catalog's
 * *verified* capabilities. It never triggers a provider request, and it
 * never shows a price -- a capability is "what data exists", not the
 * data.
 */
export function CrossAssetNotice({ option }: { option: MarketOption }) {
  if (option.analyzable) {
    return (
      <p className="vs-disclosure" data-testid="cross-asset-notice">
        <span data-testid="cross-asset-data-status">
          {crossAssetProviderStatusLabel(option.provider, option.dataStatus)}
        </span>
        {" · "}
        <span data-testid="cross-asset-capability">
          {option.provider === "MT5_REFERENCE"
            ? "Broker data checked when you analyze"
            : capabilityLabel(option.capabilities)}
        </span>
      </p>
    );
  }

  return (
    <div data-testid="cross-asset-notice">
      <StateCard
        title={`${option.label} — analysis unavailable`}
        body={CROSS_ASSET_CALIBRATION_NOTICE}
      />
      <section className="vs-card" aria-label="Data provider status">
        <div className="vs-stat">
          <span className="vs-stat__label">Data Provider Status</span>
          <span
            className="vs-data-status"
            data-status={option.dataStatus}
            data-testid="cross-asset-data-status"
          >
            {crossAssetProviderStatusLabel(option.provider, option.dataStatus)}
          </span>
        </div>
        <div className="vs-stat">
          <span className="vs-stat__label">Verified Data Capability</span>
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
          {crossAssetProviderStatusDetail(
            option.provider,
            option.dataStatus,
            option.analyzable,
          )}
        </p>
      </section>
    </div>
  );
}
