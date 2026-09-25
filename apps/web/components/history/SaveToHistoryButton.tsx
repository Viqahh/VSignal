"use client";

import { Button } from "../ui/Button";
import type { SaveState } from "../analysis/useAnalysisWorkflow";

/**
 * A5 (D99 §53/§54): manual "Save to History" action. Never auto-saves.
 * When no capture token is available (engine signing configuration
 * unavailable), the button is disabled with copy that never implies the
 * Analysis/Chart Review result itself failed.
 */
export function SaveToHistoryButton({
  saveState,
  canSave,
  onSave,
}: {
  saveState: SaveState;
  canSave: boolean;
  onSave: () => void;
}) {
  if (!canSave && saveState === "idle") {
    return (
      <div className="vs-history-save" aria-live="polite">
        <Button type="button" variant="secondary" disabled>
          Save to History
        </Button>
        <p className="vs-history-save__hint">History saving is currently unavailable.</p>
      </div>
    );
  }

  return (
    <div className="vs-history-save" aria-live="polite">
      <Button
        type="button"
        variant="secondary"
        onClick={onSave}
        disabled={saveState === "saving" || saveState === "success"}
      >
        {saveState === "saving"
          ? "Saving..."
          : saveState === "success"
            ? "Saved to History"
            : "Save to History"}
      </Button>
      {saveState === "error" && (
        <div className="vs-history-save__hint vs-history-save__hint--error">
          <span>History could not be saved.</span>{" "}
          <button type="button" className="vs-link-button" onClick={onSave}>
            Try Again
          </button>
        </div>
      )}
    </div>
  );
}
