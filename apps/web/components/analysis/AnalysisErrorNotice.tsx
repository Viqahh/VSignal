import { Button } from "../ui/Button";
import { analysisErrorCopy } from "../../lib/product/copy";

export function AnalysisErrorNotice({ code, onRetry }: { code: string | null; onRetry: () => void }) {
  return (
    <section className="vs-card" aria-live="polite">
      <div className="vs-notice vs-notice--danger" role="alert">
        {analysisErrorCopy(code ?? undefined)}
      </div>
      <Button type="button" variant="secondary" onClick={onRetry} style={{ marginTop: 12 }}>
        Coba Lagi
      </Button>
    </section>
  );
}
