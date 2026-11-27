/**
 * A12C: `/performance`.
 *
 * **A server component on purpose.** The browser must never be able to
 * address the engine's forward-analytics endpoints, so there is no
 * `app/api/performance/**` proxy and no client fetch: the selectors are
 * query parameters on this page's own URL, the evidence is read
 * server-side, and only rendered markup crosses to the browser.
 *
 * **Default off, failing closed.** `isPerformanceUiEnabled()` is false
 * unless the operator sets the gate in the process environment of an
 * access-restricted environment, and a disabled surface is a framework
 * `404` from the pre-stream proxy and `notFound()` -- not a hidden link,
 * not an empty page, and
 * not a handler that decides per request whether to answer. Nothing
 * under `/performance` resolves, so no path variant reaches a renderer.
 * See `lib/server/performanceGate.ts`; A13 owns access control and the
 * publication decision.
 *
 * No performance value is ever computed here. Every rate, count, hash
 * and version is rendered as the engine published it, and a rate the
 * engine withheld stays withheld.
 */

import { notFound } from "next/navigation";
import { StateCard } from "../../components/ui/StateCard";
import { Notice } from "../../components/ui/Notice";
import { ForwardEvidenceSection } from "../../components/performance/ForwardEvidenceSection";
import { HistoricalEvidenceSection } from "../../components/performance/HistoricalEvidenceSection";
import { PerformanceControls } from "../../components/performance/PerformanceControls";
import { PerformanceShowcase } from "../../components/performance/PerformanceShowcase";
import { HistoricalReleaseSection } from "../../components/performance/HistoricalReleaseSection";
import { SimulatedTradeWinRate } from "../../components/performance/SimulatedTradeWinRate";
import { PERFORMANCE_DISCLOSURE } from "../../lib/product/disclosures";
import {
  breakdownKeyLabel,
  performanceErrorCopy,
} from "../../lib/product/copy";
import {
  HISTORICAL_DIMENSIONS,
  isEvidenceClassId,
  resolveHistoricalDimension,
  resolveTarget,
} from "../../lib/contracts/performance";
import { performanceMode } from "../../lib/server/performanceGate";
import { publicSliceResponse, readHistoricalRelease } from "../../lib/server/publicHistoricalRelease";
import {
  loadForwardEvidence,
  loadHistoricalEvidence,
} from "../../lib/server/performanceEvidence";

// Evidence is read per request and never served from a Next cache: a
// forward slice is a live snapshot, and a cached historical page would
// outlive a revoked gate.
export const dynamic = "force-dynamic";

export const metadata = {
  title: "Performance — Victory AI",
  description:
    "Recorded evaluation outcomes for historical simulated and forward observed evidence, reported separately.",
};

/** One query parameter value, ignoring a repeated parameter's extras. */
function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

export default async function PerformancePage({
  searchParams,
}: {
  searchParams?: Promise<Record<string, string | string[] | undefined>>;
}) {
  // Decided from the process environment, never from the request: no
  // query parameter, header or path can select a mode or leave one.
  const mode = performanceMode();
  if (mode === "off") notFound();
  const releaseMode = mode === "local_historical_preview" || mode === "public_historical_release";
  const released = releaseMode
    ? readHistoricalRelease(mode === "local_historical_preview" ? "local_preview" : "public")
    : null;

  const params = (await searchParams) ?? {};
  const rawEvidence = first(params.evidence);
  // An unrecognised selection falls back to the default view rather than
  // erroring: these come from a URL, and a mistyped one is not an
  // incident. The engine validates its own inputs regardless.
  const evidence = isEvidenceClassId(rawEvidence) ? rawEvidence : "historical";
  const target = resolveTarget(first(params.target));
  const dimension = resolveHistoricalDimension(first(params.dimension));
  const dimensionLabel =
    HISTORICAL_DIMENSIONS.find((item) => item.id === dimension)?.label ??
    dimension;
  const row = first(params.row) ?? null;
  const interactivePreview = mode === "local_historical_preview" &&
    released?.release.schema_version === "a13c-historical-interactive-v2"
      ? released.release : null;
  const interactivePublic = mode === "public_historical_release" &&
    released?.release.schema_version === "a13c-historical-public-v2"
      ? released.release : null;
  const interactiveRelease = interactivePreview ?? interactivePublic;
  const privateSlice = evidence === "historical" && interactivePreview
    ? interactivePreview.slices.find((slice) => slice.population === target.historicalPopulation && slice.dimension === dimension)
    : null;
  const publicSlice = evidence === "historical" && interactivePublic
    ? interactivePublic.slices.find((slice) => slice.population === target.historicalPopulation && slice.dimension === dimension)
    : null;
  const previewSlice = privateSlice ?? (publicSlice ? publicSliceResponse(publicSlice) : null);

  /*
    A12E preview: return before any evidence is read.

    The isolation is that nothing is fetched -- not a filter applied to
    something that was. Both loaders are below this line, so there is
    no request for a parameter or a crafted route to influence.
  */
  const result =
    previewSlice
      ? { ok: true as const, data: previewSlice }
      : mode === "showcase" || releaseMode
      ? null
      : evidence === "historical"
        ? await loadHistoricalEvidence({
            population: target.historicalPopulation,
            dimension,
          })
        : await loadForwardEvidence({
            family: target.family,
            level: target.level,
          });

  const rowOptions =
    result?.ok && result.data.evidence_class === "HISTORICAL_SIMULATED"
      ? result.data.breakdowns.map((breakdown) => ({
          // The value is the exact published key -- that is what the
          // request and the saved selection carry. The label is a
          // display form, the same separation `TP1` has over `"1"`.
          value: breakdown.key,
          label: breakdownKeyLabel(dimension, breakdown.key),
        }))
      : undefined;

  return (
    <div className="vs-stack">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-3xl font-bold tracking-tight text-foreground">
              Performance
            </h1>
            {/*
              Both badges are statements of fact, not decoration: the
              surface is reachable only behind the availability gate,
              and it issues no write of any kind.
            */}
            <span className="rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-primary">
              {mode === "local_historical_preview"
              ? "Private release preview"
                : mode === "public_historical_release" && released
                  ? "Historical release"
                  : mode === "showcase" || releaseMode
                    ? "UI preview"
                    : "Internal preview"}
            </span>
          </div>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-secondary-foreground">
            Recorded evaluation outcomes against a frozen target policy.
            Historical simulated and forward observed evidence are always
            reported separately, never combined.
          </p>
        </div>
        <span className="shrink-0 self-start rounded-md border border-border bg-secondary/40 px-3 py-1.5 text-xs text-secondary-foreground">
          Read-only analytics
        </span>
      </div>

      <Notice>{PERFORMANCE_DISCLOSURE}</Notice>

      {interactiveRelease ? (
        <>
          <PerformanceControls evidence={evidence} target={target.id} dimension={dimension}
            rowOptions={rowOptions} row={row ?? undefined} />
          {previewSlice ? (
            <HistoricalEvidenceSection response={previewSlice} dimensionLabel={dimensionLabel}
              selectedKey={row} target={target.id}
              publicRelease={interactivePublic ? { id: interactivePublic.release_id, sha256: released!.artifactSha256 } : undefined} />
          ) : (
            <StateCard title={interactivePublic ? "Evidence unavailable in this historical release" : "Evidence unavailable in this private release preview"}
              body={evidence === "forward"
                ? "Forward results require qualifying observed A11/A12 evidence and are not in this historical artifact."
                : interactivePublic
                  ? "This finite release contains only explicitly approved instrument and timeframe rows. The requested selection is unavailable."
                  : "This finite preview contains instrument and timeframe rows only. Select one of those published dimensions."}
              testId="performance-unavailable" />
          )}
        </>
      ) : releaseMode && released?.release.schema_version === "a13c-historical-release-v1" ? (
        <HistoricalReleaseSection
          release={released.release}
          artifactSha256={released.artifactSha256}
          localPreview={mode === "local_historical_preview"}
        />
      ) : mode === "showcase" || releaseMode || result === null ? (
        <PerformanceShowcase
          evidence={releaseMode ? "historical" : evidence}
          target={releaseMode ? "CRYPTO_TP1" : target.id}
          targetLabel={releaseMode ? "Crypto TP1" : target.label}
          dimension={releaseMode ? "asset_class" : dimension}
          dimensionLabel={releaseMode ? "Asset class" : dimensionLabel}
        />
      ) : (
        <>
          <PerformanceControls
            evidence={evidence}
            target={target.id}
            dimension={dimension}
            rowOptions={rowOptions}
            row={row ?? undefined}
          />

          {!result!.ok ? (
            <StateCard
              // An unavailable or withheld slice is a valid outcome of the
              // evidence discipline, not an application failure, so only a
              // genuine transport error is styled and announced as one.
              tone={
                result!.code === "ENGINE_UPSTREAM_ERROR" ||
                result!.code === "ENGINE_UPSTREAM_TIMEOUT" ||
                result!.code === "EVIDENCE_CONTRACT_MISMATCH"
                  ? "danger"
                  : "default"
              }
              title={
                result!.code === "POPULATION_BELOW_DISCLOSURE_FLOOR"
                  ? "Withheld — population below the disclosure minimum"
                  : result!.code === "ANALYTICS_NOT_ENABLED"
                    ? "Performance analytics are not enabled"
                    : "Evidence is unavailable"
              }
              body={performanceErrorCopy(result!.code)}
              testId="performance-unavailable"
            />
          ) : result!.data.evidence_class === "HISTORICAL_SIMULATED" ? (
            <HistoricalEvidenceSection
              response={result!.data}
              dimensionLabel={dimensionLabel}
              selectedKey={row}
              target={target.id}
            />
          ) : (
            <ForwardEvidenceSection response={result!.data} />
          )}
        </>
      )}
      <SimulatedTradeWinRate evidence={interactiveRelease ? evidence : releaseMode ? "historical" : evidence} />
    </div>
  );
}
