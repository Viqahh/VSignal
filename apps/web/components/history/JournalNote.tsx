"use client";

import { useRef, useState } from "react";
import { Button } from "../ui/Button";
import { saveHistoryNote, ApiError } from "../../lib/api/client";
import { formatUtcTimestamp } from "../../lib/format/datetime";
import type { HistoryNoteRevision } from "../../lib/contracts/history";

const MAX_NOTE_LENGTH = 4000;

/** The logical identity of one pending note-save attempt (D100 Finding
 * 2): a transport-failure retry of the exact same attempt must reuse
 * the exact same `Idempotency-Key`, or the backend's own idempotent-
 * replay handling can never recognize it as a retry -- it would see a
 * fresh key with the same `expected_revision` the first (already
 * committed) attempt already consumed, and correctly, but confusingly,
 * report `HISTORY_NOTE_CONFLICT`. */
interface PendingNoteSave {
  entryId: string;
  expectedRevision: number;
  noteText: string;
  idempotencyKey: string;
}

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

  // Survives across failed-attempt retries (a ref, not state) so a
  // retry click with an unchanged entry/revision/draft reuses the same
  // key; a genuinely new logical mutation (draft edited, revision
  // advanced by a successful save, or a different entry) always gets a
  // fresh one. Cleared on success and on a real (non-transport)
  // conflict, since neither is a "retry the same attempt" situation.
  const pendingSaveRef = useRef<PendingNoteSave | null>(null);

  const handleSave = async () => {
    const pending = pendingSaveRef.current;
    const isSameLogicalAttempt =
      pending !== null &&
      pending.entryId === entryId &&
      pending.expectedRevision === revision &&
      pending.noteText === draft;
    const idempotencyKey = isSameLogicalAttempt ? pending.idempotencyKey : crypto.randomUUID();
    pendingSaveRef.current = {
      entryId,
      expectedRevision: revision,
      noteText: draft,
      idempotencyKey,
    };

    setStatus("saving");
    try {
      const result = await saveHistoryNote({
        id: entryId,
        expectedRevision: revision,
        noteText: draft,
        idempotencyKey,
      });
      pendingSaveRef.current = null;
      setRevision(result.revision);
      setSavedText(result.note_text);
      setSavedAt(result.created_at);
      setDraft(result.note_text);
      setStatus("idle");
    } catch (error) {
      if (error instanceof ApiError && error.code === "HISTORY_NOTE_CONFLICT") {
        // A genuine stale-revision conflict (or an idempotency-key
        // reused for a different payload) is not a transport failure to
        // retry identically -- clear the pending key so the user's next
        // action (after reloading) starts a fresh logical mutation.
        pendingSaveRef.current = null;
        setStatus("conflict");
      } else {
        // Transport/unexpected failure: keep `pendingSaveRef` exactly as
        // set above so an unchanged retry reuses this same key.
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
