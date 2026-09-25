"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { ChevronDown, Search } from "lucide-react";
import { groupMarketOptions, type MarketOption } from "../../lib/product/markets";
import { cn } from "../../lib/utils";

/**
 * The grouped, searchable market selector (Figma `MarketSelector`, D163G).
 *
 * The universe can now reach a dozen-plus instruments across five groups, so
 * a native `<select>` had become a long scroll with no way to filter. This
 * keeps the same data and the same `onChange(value)` contract, and rebuilds
 * the keyboard and screen-reader behaviour the native control gave for free:
 * a `combobox`/`listbox` pair, arrow-key navigation, Enter/Space to commit,
 * Escape to dismiss, and focus returned to the trigger on close.
 *
 * Options come entirely from the production catalog -- nothing here invents
 * a market. Every market stays selectable, including ones with no verified
 * capability: selecting them is how the supervisor reaches their honest
 * unavailable state, so hiding or disabling them would hide the truth.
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
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const wrapperRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const listboxId = useId();
  const hintId = hint ? `${id}-hint` : undefined;

  const groups = useMemo(() => groupMarketOptions(options), [options]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return groups;
    return groups
      .map((group) => ({
        ...group,
        options: group.options.filter(
          (option) =>
            option.label.toLowerCase().includes(needle) ||
            option.value.toLowerCase().includes(needle),
        ),
      }))
      .filter((group) => group.options.length > 0);
  }, [groups, query]);

  // Flattened, because arrow keys move across group boundaries.
  const flat = useMemo(
    () => filtered.flatMap((group) => group.options),
    [filtered],
  );

  const selectedLabel =
    options.find((option) => option.value === value)?.label ?? value;

  const close = (returnFocus: boolean) => {
    setOpen(false);
    setQuery("");
    if (returnFocus) triggerRef.current?.focus();
  };

  /**
   * Opening highlights the current selection. Done here rather than in an
   * effect so the highlight is set once, at the moment of opening, instead
   * of being recomputed on every render while the user types a filter.
   */
  const openList = () => {
    setActiveIndex(Math.max(0, flat.findIndex((option) => option.value === value)));
    setOpen(true);
  };

  // Focus is a DOM side effect, so it stays in an effect -- but no state
  // is written here.
  useEffect(() => {
    if (open) searchRef.current?.focus();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      if (!wrapperRef.current?.contains(event.target as Node)) close(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [open]);

  const commit = (next: string) => {
    onChange(next);
    close(true);
  };

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault();
      close(true);
      return;
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (flat.length === 0) return;
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActiveIndex((current) => (current + step + flat.length) % flat.length);
      return;
    }
    if (event.key === "Enter") {
      event.preventDefault();
      const option = flat[activeIndex];
      if (option) commit(option.value);
    }
  }

  return (
    <div className="flex flex-col gap-1.5" ref={wrapperRef}>
      <label
        htmlFor={id}
        className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground"
      >
        {label}
      </label>

      <div className="relative">
        <button
          ref={triggerRef}
          id={id}
          type="button"
          role="combobox"
          aria-expanded={open}
          aria-haspopup="listbox"
          aria-controls={open ? listboxId : undefined}
          aria-describedby={hintId}
          onClick={() => (open ? close(true) : openList())}
          onKeyDown={(event) => {
            if (!open && (event.key === "ArrowDown" || event.key === "Enter")) {
              event.preventDefault();
              openList();
            }
          }}
          className="flex h-11 w-full items-center justify-between gap-2 rounded-md border border-border bg-card pl-4 pr-3 text-left text-sm font-medium transition-colors hover:border-primary/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <span className="truncate">{selectedLabel}</span>
          <ChevronDown
            size={16}
            aria-hidden="true"
            className={cn(
              "shrink-0 text-secondary-foreground transition-transform",
              open && "rotate-180",
            )}
          />
        </button>

        {open && (
          <div
            className="absolute left-0 right-0 top-full z-50 mt-1 overflow-hidden rounded-lg border border-border bg-card shadow-xl shadow-black/50"
            onKeyDown={onKeyDown}
          >
            <div className="relative border-b border-border/50 p-2">
              <Search
                size={14}
                aria-hidden="true"
                className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-secondary-foreground"
              />
              <input
                ref={searchRef}
                type="text"
                value={query}
                onChange={(event) => {
                  setQuery(event.target.value);
                  setActiveIndex(0);
                }}
                placeholder="Search markets…"
                aria-label="Search markets"
                className="h-8 w-full rounded bg-secondary/50 pl-8 pr-3 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary/50"
              />
            </div>

            <ul
              id={listboxId}
              role="listbox"
              aria-label={label}
              className="max-h-[320px] overflow-y-auto p-1 py-2"
            >
              {flat.length === 0 && (
                <li className="p-3 text-center text-xs text-secondary-foreground">
                  No markets found
                </li>
              )}
              {filtered.map((group) => (
                <li key={group.id} role="presentation">
                  <p className="px-3 py-1 text-[10px] font-bold uppercase tracking-widest text-secondary-foreground/70">
                    {group.label}
                  </p>
                  <ul role="presentation">
                    {group.options.map((option) => {
                      const index = flat.indexOf(option);
                      return (
                        <li key={option.value} role="presentation">
                          <button
                            type="button"
                            role="option"
                            aria-selected={value === option.value}
                            onMouseEnter={() => setActiveIndex(index)}
                            onClick={() => commit(option.value)}
                            className={cn(
                              "flex w-full items-center justify-between gap-2 rounded-md px-3 py-2 text-left text-sm transition-colors",
                              value === option.value
                                ? "bg-primary/20 font-medium text-primary"
                                : "text-foreground hover:bg-secondary",
                              index === activeIndex &&
                                value !== option.value &&
                                "bg-secondary",
                            )}
                          >
                            <span className="truncate">{option.label}</span>
                            {value === option.value && (
                              <span
                                aria-hidden="true"
                                className="h-1.5 w-1.5 shrink-0 rounded-full bg-primary"
                              />
                            )}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {hint && (
        <p id={hintId} className="text-xs text-secondary-foreground">
          {hint}
        </p>
      )}
    </div>
  );
}
