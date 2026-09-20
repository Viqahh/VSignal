"use client";

import type { ButtonHTMLAttributes } from "react";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost";
}

export function Button({ variant = "primary", className, ...props }: ButtonProps) {
  const variantClass =
    variant === "secondary" ? " vs-button--secondary" : variant === "ghost" ? " vs-button--ghost" : "";
  return <button className={`vs-button${variantClass}${className ? ` ${className}` : ""}`} {...props} />;
}
