"use client";

import { useRef, useState } from "react";
import { ALLOWED_CHART_IMAGE_MIME_TYPES } from "../../lib/product/constants";

export function UploadZone({
  onFileSelected,
  previewUrl,
}: {
  onFileSelected: (file: File | null) => void;
  previewUrl: string | null;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = useState(false);

  return (
    <div
      className="vs-upload-zone"
      data-active={dragActive}
      onDragOver={(event) => {
        event.preventDefault();
        setDragActive(true);
      }}
      onDragLeave={() => setDragActive(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragActive(false);
        const dropped = event.dataTransfer.files?.[0] ?? null;
        onFileSelected(dropped);
      }}
    >
      <label className="vs-file-input-label" htmlFor="chart-file-input">
        Pilih File Chart
      </label>
      <input
        ref={inputRef}
        id="chart-file-input"
        type="file"
        accept={ALLOWED_CHART_IMAGE_MIME_TYPES.join(",")}
        style={{ position: "absolute", width: 1, height: 1, opacity: 0, overflow: "hidden" }}
        onChange={(event) => onFileSelected(event.target.files?.[0] ?? null)}
      />
      <p style={{ color: "var(--muted)", fontSize: 13, marginTop: 10 }}>
        atau seret file ke area ini
      </p>
      <p style={{ color: "var(--muted)", fontSize: 12.5 }}>PNG, JPG, WEBP · maksimum 8 MB</p>

      {previewUrl && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={previewUrl} alt="Pratinjau chart yang dipilih" className="vs-preview-image" />
      )}
    </div>
  );
}
