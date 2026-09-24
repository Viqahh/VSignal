"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BrainCircuit,
  History as HistoryIcon,
  LineChart,
  Menu,
  ScanSearch,
  X,
} from "lucide-react";
import { cn } from "../../lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Analisis", icon: Activity },
  { href: "/signal-ai", label: "Signal AI", icon: BrainCircuit },
  { href: "/scanner", label: "Scanner", icon: ScanSearch },
  { href: "/history", label: "Riwayat", icon: HistoryIcon },
  { href: "/chart-review", label: "Review Chart", icon: LineChart },
];

/**
 * Whether a nav destination owns the current route.
 *
 * Exact equality alone loses the section on nested routes -- viewing
 * `/history/[id]` left no nav item marked current (D142). The `/` root
 * would match everything under a prefix rule, so it stays exact; every
 * other item also owns its subtree. The `/` in the prefix is the point:
 * a bare `startsWith` would let `/history-other` light up `/history`.
 */
export function isNavItemActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

/**
 * The Figma application shell (D163G): a persistent sidebar on desktop and
 * a dismissible drawer on mobile, over Next's `Link`/`usePathname`.
 *
 * Deliberately absent, both from the Figma prototype:
 *
 * - the "Market Data: Fresh / Binance / OANDA Agg / <100ms lag" popover.
 *   VSignal exposes no authoritative global data-health endpoint, so every
 *   value in it would be invented -- and a fabricated freshness badge is
 *   exactly the kind of claim this product refuses to make.
 * - the User avatar and Settings entries. There is no account or settings
 *   surface behind them, and a control that does nothing is worse than no
 *   control.
 */
export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);

  const closeDrawer = useCallback(() => setDrawerOpen(false), []);

  // Escape closes the drawer, and focus returns to the control that opened
  // it -- otherwise a keyboard user is left focused on a hidden element.
  useEffect(() => {
    if (!drawerOpen) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setDrawerOpen(false);
        menuButtonRef.current?.focus();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen]);

  // Move focus into the drawer when it opens, so the next Tab lands inside
  // it rather than continuing through the page behind it.
  useEffect(() => {
    if (drawerOpen) closeButtonRef.current?.focus();
  }, [drawerOpen]);

  return (
    <div className="min-h-screen bg-background text-foreground font-sans antialiased">
      {drawerOpen && (
        <div
          className="fixed inset-0 z-30 bg-background/80 backdrop-blur-sm lg:hidden"
          onClick={closeDrawer}
          aria-hidden="true"
        />
      )}

      <aside
        id="vs-sidebar"
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 max-w-[85vw] flex-col border-r border-border bg-card",
          "transition-transform duration-200 ease-in-out lg:translate-x-0",
          drawerOpen ? "translate-x-0" : "-translate-x-full",
        )}
        // The sidebar is permanent furniture on desktop; only the mobile
        // drawer is a dialog, so the role is applied only while it is one.
        {...(drawerOpen ? { role: "dialog", "aria-modal": true } : {})}
        aria-label="Navigasi utama"
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-6">
          <span className="text-xl font-bold tracking-tight">
            <span className="text-primary">V</span>Signal
          </span>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={closeDrawer}
            className="rounded-md p-1 text-secondary-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:hidden"
            aria-label="Tutup navigasi"
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>

        <nav
          className="flex flex-1 flex-col gap-1 overflow-y-auto px-3 py-6"
          aria-label="Navigasi utama"
        >
          <p className="mb-2 px-3 text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
            Menu
          </p>
          {NAV_ITEMS.map((item) => {
            const active = isNavItemActive(pathname, item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={closeDrawer}
                data-active={active}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium transition-colors",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  active
                    ? "border border-primary/20 bg-primary/10 text-primary"
                    : "border border-transparent text-secondary-foreground hover:bg-secondary hover:text-foreground",
                )}
              >
                <Icon
                  size={18}
                  aria-hidden="true"
                  className={active ? "text-primary" : "text-secondary-foreground"}
                />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <p className="border-t border-border px-6 py-4 text-xs text-muted-foreground">
          Decision support, bukan jaminan profit.
        </p>
      </aside>

      <div className="flex min-h-screen min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-border bg-card/80 px-4 backdrop-blur-sm lg:hidden">
          <button
            ref={menuButtonRef}
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Buka navigasi"
            aria-expanded={drawerOpen}
            aria-controls="vs-sidebar"
            className="rounded-md p-1 text-secondary-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Menu size={20} aria-hidden="true" />
          </button>
          <span className="font-bold tracking-tight">
            <span className="text-primary">V</span>Signal
          </span>
        </header>

        <main
          id="main-content"
          className="mx-auto w-full max-w-7xl flex-1 p-4 lg:p-8"
        >
          {children}
        </main>
      </div>
    </div>
  );
}
