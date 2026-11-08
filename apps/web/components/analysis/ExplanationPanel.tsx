import { Button } from "../ui/Button";
import { Skeleton } from "../ui/Skeleton";
import type { AsyncState } from "./useAnalysisWorkflow";
import type { PublicExplanationResult } from "../../lib/contracts/explanation";
import { EXPLANATION_REASON_COPY, analysisErrorCopy } from "../../lib/product/copy";
import { AI_EXPLANATION_DISCLOSURE } from "../../lib/product/disclosures";

type StructuredExplanationSections = {
  market_context?: string;
  why_technical_bias_exists?: string;
  supporting_evidence?: readonly { statement: string; fact_refs?: readonly string[] }[];
  contradicting_evidence?: readonly { statement: string; fact_refs?: readonly string[] }[];
  risk_invalidation?: string;
  what_would_change_interpretation?: string;
  limitations?: readonly string[];
};

export function ExplanationPanel({
  explanation,
  canRequest,
  snapshotReplaced,
  onRequest,
}: {
  explanation: AsyncState<PublicExplanationResult>;
  canRequest: boolean;
  snapshotReplaced: boolean;
  onRequest: () => void;
}) {
  return (
    <section className="vs-card" aria-labelledby="ai-explanation-heading">
      <span className="vs-ai-tag">AI · Non-authoritative</span>
      <h2 id="ai-explanation-heading" className="vs-card__title" style={{ marginTop: 8 }}>
        AI Explanation
      </h2>

      {snapshotReplaced && (
        <div className="vs-notice" role="status" style={{ marginBottom: 14 }}>
          Analysis was updated to match the snapshot used by the AI Explanation.
        </div>
      )}

      {explanation.status === "idle" && (
        <Button
          type="button"
          variant="secondary"
          onClick={onRequest}
          disabled={!canRequest}
        >
          Explain with AI
        </Button>
      )}

      {explanation.status === "loading" && (
        <div aria-live="polite" aria-busy="true">
          <p style={{ marginTop: 0 }}>Generating AI Explanation...</p>
          <Skeleton height={14} width="90%" />
          <div style={{ height: 8 }} />
          <Skeleton height={14} width="70%" />
        </div>
      )}

      {explanation.status === "error" && (
        <div aria-live="polite">
          <div className="vs-notice vs-notice--danger" role="alert">
            {analysisErrorCopy(explanation.errorCode ?? undefined)}
          </div>
          <Button type="button" variant="secondary" onClick={onRequest} style={{ marginTop: 12 }}>
            Try Again
          </Button>
        </div>
      )}

      {explanation.status === "success" && explanation.data && (
        <div aria-live="polite">
          <ExplanationResultView result={explanation.data} onRetry={onRequest} />
        </div>
      )}

      <div className="vs-disclosure">{AI_EXPLANATION_DISCLOSURE}</div>
    </section>
  );
}

export function ExplanationResultView({
  result,
  onRetry,
}: {
  result: PublicExplanationResult;
  onRetry?: () => void;
}) {
  if (result.status !== "AVAILABLE" || !result.sections) {
    const reasonCopy = result.reason_code ? EXPLANATION_REASON_COPY[result.reason_code] : null;
    return (
      <div>
        <div className="vs-notice" role="status">
          <strong>{reasonCopy?.title ?? "AI Explanation is unavailable."}</strong>
          <div>{reasonCopy?.body ?? ""}</div>
        </div>
        {onRetry && (
          <Button type="button" variant="secondary" onClick={onRetry} style={{ marginTop: 12 }}>
            Try Again
          </Button>
        )}
      </div>
    );
  }

  return (
    <div>
      <StructuredExplanationSectionsView sections={result.sections} />

      {(result.provider || result.model) && (
        <p style={{ fontSize: 12, color: "var(--muted)" }}>
          {result.provider ?? "—"} · {result.model ?? "—"}
        </p>
      )}
    </div>
  );
}

export function StructuredExplanationSectionsView({
  sections,
}: {
  sections: StructuredExplanationSections;
}) {
  return (
    <div data-testid="structured-explanation-sections">
      <TextSection title="Market Context" value={sections.market_context} />
      <TextSection
        title="Why This Signal Appeared"
        value={sections.why_technical_bias_exists}
      />
      <EvidenceList title="Supporting Evidence" items={sections.supporting_evidence ?? []} />
      <EvidenceList
        title="Contradicting Evidence"
        items={sections.contradicting_evidence ?? []}
      />
      <TextSection title="Trade Plan / Risk" value={sections.risk_invalidation} />
      <TextSection
        title="What Would Change This Interpretation"
        value={sections.what_would_change_interpretation}
      />
      {(sections.limitations?.length ?? 0) > 0 && (
        <section className="vs-ai-section">
          <h3 className="vs-ai-section__title">Limitations</h3>
          <ul className="vs-ai-evidence">
            {sections.limitations?.map((limitation, index) => (
              <li key={index}>{limitation}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function TextSection({ title, value }: { title: string; value?: string }) {
  if (!value) return null;
  return (
    <section className="vs-ai-section">
      <h3 className="vs-ai-section__title">{title}</h3>
      <p className="vs-ai-section__body">{value}</p>
    </section>
  );
}

/**
 * Evidence stays a list of separate claims rather than a merged paragraph:
 * each item is one grounded statement, and running them together would
 * blur which fact supports which claim.
 */
function EvidenceList({
  title,
  items,
}: {
  title: string;
  items: readonly { statement: string; fact_refs?: readonly string[] }[];
}) {
  if (items.length === 0) return null;
  return (
    <section className="vs-ai-section">
      <h3 className="vs-ai-section__title">{title}</h3>
      <ul className="vs-ai-evidence">
        {items.map((item, index) => (
          <li key={index}>{item.statement}</li>
        ))}
      </ul>
    </section>
  );
}
