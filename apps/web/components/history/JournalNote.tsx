"use client";

import { useState } from "react";
import { Button } from "../ui/Button";
import { saveHistoryNote, ApiError } from "../../lib/api/client";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import type { HistoryNoteRevision } from "../../lib/contracts/history";

const MAX_NOTE_LENGTH = 4000;

/**
 * A5 (D99 §63/§64): plain-text journal note, append-only revisions via
 * optimistic concurrency. Never renders HTML -- React's default text
 * rendering already escapes the note; `dangerouslySetInnerHTML` is
 * never used here.
 */
export function JournalNote({
  entryId,
  initialNote,
}: {
  entryId: string;
  initialNote: HistoryNoteRevision | null;
}) {
  const [revision, setRevision] = useState(initialNote?.revision ?? 0);
  const [savedText, setSavedText] = useState(initialNote?.note_text ?? "");
  const [savedAt, setSavedAt] = useState<string | null>(initialNote?.created_at ?? null);
  const [draft, setDraft] = useState(initialNote?.note_text ?? "");
  const [status, setStatus] = useState<"idle" | "saving" | "conflict" | "error">("idle");

  const handleSave = async () => {
    setStatus("saving");
    try {
      const result = await saveHistoryNote({
        id: entryId,
        expectedRevision: revision,
        noteText: draft,
        idempotencyKey: crypto.randomUUID(),
      });
      setRevision(result.revision);
      setSavedText(result.note_text);
      setSavedAt(result.created_at);
      setDraft(result.note_text);
      setStatus("idle");
    } catch (error) {
      if (error instanceof ApiError && error.code === "HISTORY_NOTE_CONFLICT") {
        setStatus("conflict");
      } else {
        setStatus("error");
      }
    }
  };

  return (
    <section className="vs-card" aria-labelledby="journal-note-heading">
      <h2 id="journal-note-heading" className="vs-card__title">
        Catatan Jurnal
      </h2>

      {savedText && (
        <p style={{ fontSize: 12, color: "var(--muted)", margin: "0 0 8px" }}>
          Revisi {revision}
          {savedAt ? ` · disimpan ${formatUtcTimestamp(savedAt)}` : ""}
        </p>
      )}

      <label htmlFor="journal-note-textarea" style={{ display: "block", marginBottom: 6 }}>
        Catatan (opsional, teks biasa)
      </label>
      <textarea
        id="journal-note-textarea"
        className="vs-journal-textarea"
        value={draft}
        maxLength={MAX_NOTE_LENGTH}
        onChange={(event) => setDraft(event.target.value)}
      />
      <p className="vs-journal-char-count">
        {draft.length} / {MAX_NOTE_LENGTH}
      </p>

      {status === "conflict" && (
        <div className="vs-notice vs-notice--warning" role="alert" style={{ marginBottom: 12 }}>
          Catatan ini berubah sejak terakhir dimuat. Muat ulang catatan terbaru sebelum menyimpan
          lagi.
        </div>
      )}
      {status === "error" && (
        <div className="vs-notice vs-notice--danger" role="alert" style={{ marginBottom: 12 }}>
          Catatan belum dapat disimpan. Coba lagi.
        </div>
      )}

      <Button
        type="button"
        variant="secondary"
        onClick={() => void handleSave()}
        disabled={status === "saving" || status === "conflict"}
      >
        {status === "saving" ? "Menyimpan..." : "Simpan Catatan"}
      </Button>
    </section>
  );
}
