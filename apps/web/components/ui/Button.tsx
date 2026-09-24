"use client";

import type { ButtonHTMLAttributes } from "react";
import { cn } from "../../lib/utils";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost";
}

const VARIANTS = {
  primary:
    "bg-primary text-primary-foreground hover:bg-primary/90 border border-transparent shadow-sm",
  secondary:
    "bg-secondary text-foreground hover:bg-secondary/80 border border-transparent",
  ghost:
    "border border-transparent text-secondary-foreground hover:bg-secondary/50 hover:text-foreground",
} as const;

/**
 * The production button, restyled to the Figma system in D163G. The API is
 * unchanged, so every existing call site keeps working; `vs-button` is kept
 * as a hook for the remaining legacy layout rules.
 */
export function Button({ variant = "primary", className, ...props }: ButtonProps) {
  return (
    <button
      className={cn(
        "vs-button inline-flex h-10 items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background",
        "disabled:pointer-events-none disabled:opacity-50",
        VARIANTS[variant],
        className,
      )}
      {...props}
    />
  );
}
