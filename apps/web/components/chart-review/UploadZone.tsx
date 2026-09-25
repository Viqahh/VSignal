"use client";

import { useRef, useState } from "react";
import { ImageUp } from "lucide-react";
import { ALLOWED_CHART_IMAGE_MIME_TYPES } from "../../lib/product/constants";
import { cn } from "../../lib/utils";

/**
 * The Figma upload surface over the accepted chart-review inputs (D163G).
 *
 * The prototype's decorative Unsplash trading photograph is deliberately
 * absent: the only image this component ever renders is the operator's own
 * uploaded file, via the real object URL the workflow owns.
 */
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
      className={cn(
        "flex flex-col items-center rounded-xl border border-dashed p-8 text-center transition-colors",
        dragActive
          ? "border-primary bg-primary/5"
          : "border-border bg-card hover:border-primary/40",
      )}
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
      <ImageUp
        size={28}
        aria-hidden="true"
        className="mb-3 text-secondary-foreground"
      />
      <label
        className="inline-flex h-10 cursor-pointer items-center justify-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90 focus-within:ring-2 focus-within:ring-ring"
        htmlFor="chart-file-input"
      >
        Choose Chart File
      </label>
      <input
        ref={inputRef}
        id="chart-file-input"
        type="file"
        accept={ALLOWED_CHART_IMAGE_MIME_TYPES.join(",")}
        className="vs-sr-only"
        onChange={(event) => onFileSelected(event.target.files?.[0] ?? null)}
      />
      <p className="mt-3 text-sm text-secondary-foreground">
        or drag a file into this area
      </p>
      <p className="mt-1 text-xs text-muted-foreground">
        PNG, JPG, WEBP · maximum 8 MB
      </p>

      {previewUrl && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={previewUrl}
          alt="Preview of the selected chart"
          className="mt-5 max-h-80 w-full rounded-lg border border-border object-contain"
        />
      )}
    </div>
  );
}
