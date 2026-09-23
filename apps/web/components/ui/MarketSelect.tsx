"use client";

import type { ChangeEvent } from "react";
import { groupMarketOptions, type MarketOption } from "../../lib/product/markets";

/**
 * One grouped market selector for the whole supervisor universe.
 *
 * Uses a native `<select>` with `<optgroup>`: grouping, keyboard
 * navigation, screen-reader group announcement and the platform's own
 * mobile picker all come for free, and the control stays identical to the
 * accepted `Select` on every viewport.
 */
export function MarketSelect({
  id,
  label,
  value,
  options,
  onChange,
  hint,
}: {
  id: string;
  label: string;
  value: string;
  options: readonly MarketOption[];
  onChange: (value: string) => void;
  hint?: string;
}) {
  const groups = groupMarketOptions(options);
  const hintId = hint ? `${id}-hint` : undefined;

  return (
    <div className="vs-field">
      <label htmlFor={id}>{label}</label>
      <select
        id={id}
        className="vs-select"
        value={value}
        aria-describedby={hintId}
        onChange={(event: ChangeEvent<HTMLSelectElement>) => onChange(event.target.value)}
      >
        {groups.map((group) => (
          <optgroup key={group.id} label={group.label}>
            {group.options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
      {hint && (
        <p id={hintId} className="vs-meta">
          {hint}
        </p>
      )}
    </div>
  );
}
