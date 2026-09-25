import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Merge Tailwind classes so a caller's override actually wins.
 *
 * Plain concatenation leaves both `p-5` and a caller's `p-0` in the class
 * list and lets source order decide; `twMerge` resolves the conflict in
 * favour of the later class, which is what every call site assumes.
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
