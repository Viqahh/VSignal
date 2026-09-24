"use client";

import { useRef } from "react";
import { cn } from "../../lib/utils";

export interface TimeframeChoice {
  value: string;
  label: string;
}

/**
 * The Figma timeframe control: one visible chip per verified interval.
 *
 * A radiogroup rather than a listbox, because the options are few and the
 * point is that the supervisor can *see* which intervals a market actually
 * supports without opening anything -- SPX offering only `D1` should be
 * obvious at a glance, not discovered by scrolling a dropdown.
 *
 * It uses a roving tabindex, so the whole group is a single tab stop and
 * arrow keys move between chips. Making every chip focusable would force a
 * keyboard user to Tab past seven controls to reach Analyze, and would put
 * Tab focus on a chip that is not the selected one.
 *
 * Options are supplied by the caller from the production capability
 * catalog; this component never derives or widens them.
 */
export function TimeframeSelect({
  id,
  label = "Timeframe",
  value,
  options,
  onChange,
  disabled,
}: {
  id: string;
  label?: string;
  value: string;
  options: readonly TimeframeChoice[];
  onChange: (value: string) => void;
  disabled?: boolean;
}) {
  const groupRef = useRef<HTMLDivElement>(null);
  const selectedIndex = Math.max(
    0,
    options.findIndex((option) => option.value === value),
  );

  function focusChip(index: number) {
    const chips = groupRef.current?.querySelectorAll<HTMLButtonElement>(
      '[role="radio"]',
    );
    chips?.[index]?.focus();
  }

  function onKeyDown(event: React.KeyboardEvent) {
    const forward = event.key === "ArrowRight" || event.key === "ArrowDown";
    const back = event.key === "ArrowLeft" || event.key === "ArrowUp";
    if (!forward && !back) return;
    event.preventDefault();
    if (disabled || options.length === 0) return;

    // Arrow keys both move focus and commit, which is the standard
    // radiogroup behaviour.
    const next =
      (selectedIndex + (forward ? 1 : -1) + options.length) % options.length;
    onChange(options[next].value);
    focusChip(next);
  }

  return (
    <div className="flex flex-col gap-1.5">
      <span
        id={`${id}-label`}
        className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground"
      >
        {label}
      </span>
      <div
        ref={groupRef}
        role="radiogroup"
        aria-labelledby={`${id}-label`}
        id={id}
        onKeyDown={onKeyDown}
        className="flex flex-wrap gap-2"
      >
        {options.map((option, index) => {
          const selected = option.value === value;
          return (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={selected}
              // Roving tabindex: only the selected chip is in the tab order.
              tabIndex={index === selectedIndex ? 0 : -1}
              disabled={disabled}
              onClick={() => onChange(option.value)}
              className={cn(
                "h-10 rounded-md border px-4 text-sm font-medium transition-colors",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background",
                selected
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-card text-secondary-foreground hover:border-primary/50 hover:text-foreground",
                disabled && "pointer-events-none opacity-50",
              )}
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
