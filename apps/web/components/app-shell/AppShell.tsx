"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  BrainCircuit,
  History as HistoryIcon,
  LineChart,
  Menu,
  ScanSearch,
  ShieldCheck,
  UserRound,
  X,
} from "lucide-react";
import { cn } from "../../lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Analysis", icon: Activity },
  { href: "/signal-ai", label: "Signal AI", icon: BrainCircuit },
  { href: "/scanner", label: "Scanner", icon: ScanSearch },
  { href: "/history", label: "History", icon: HistoryIcon },
  { href: "/chart-review", label: "Chart Review", icon: LineChart },
];

/**
 * A12C adds exactly one destination, and only where the Performance
 * surface is actually reachable.
 *
 * The flag is resolved by the server-only performance gate module and
 * handed down as a prop: this is a Client Component, so it must not --
 * and structurally cannot -- read the gate itself. Hiding the link is
 * cosmetic; `/performance` is a framework 404 when the gate is off, so
 * the absent link is a consequence of the boundary rather than the
 * boundary itself.
 */
const PERFORMANCE_NAV_ITEM = {
  href: "/performance",
  label: "Performance",
  icon: BarChart3,
};
const GOLD_NAV_ITEM = { href: "/gold", label: "Gold Monitor", icon: ShieldCheck };
const ACCOUNT_NAV_ITEM = { href: "/account", label: "Account", icon: UserRound };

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
 *   Victory AI exposes no authoritative global data-health endpoint, so every
 *   value in it would be invented -- and a fabricated freshness badge is
 *   exactly the kind of claim this product refuses to make.
 * - the User avatar and Settings entries. There is no account or settings
 *   surface behind them, and a control that does nothing is worse than no
 *   control.
 *
 * While the drawer is open it is a real modal: the page behind it is
 * `inert`, so nothing there is focusable or reachable by assistive
 * technology, and Tab wraps within the drawer's own controls.
 */
export function AppShell({
  children,
  performanceEnabled,
  goldEnabled,
  platformEnabled,
}: {
  children: React.ReactNode;
  performanceEnabled?: boolean;
  goldEnabled?: boolean;
  platformEnabled?: boolean;
}) {
  const pathname = usePathname();
  useEffect(() => {
    document.documentElement.lang = pathname === "/account" || pathname === "/gold" ? "id" : "en";
  }, [pathname]);
  const navItems = useMemo(
    () =>
      [...NAV_ITEMS, ...(goldEnabled ? [GOLD_NAV_ITEM] : []), ...(performanceEnabled ? [PERFORMANCE_NAV_ITEM] : []), ...(platformEnabled ? [ACCOUNT_NAV_ITEM] : [])],
    [performanceEnabled, goldEnabled, platformEnabled],
  );
  const [drawerOpen, setDrawerOpen] = useState(false);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const drawerRef = useRef<HTMLElement>(null);
  const restoreFocusRef = useRef(false);

  const closeDrawer = useCallback(() => setDrawerOpen(false), []);

  /**
   * Close and hand focus back to the opener.
   *
   * The focus move has to wait for the re-render: the menu button lives
   * inside the container that is `inert` while the drawer is open, and
   * calling `focus()` on an inert element does nothing. Requesting it here
   * and performing it in the effect below means the attribute is already
   * gone by the time focus moves.
   */
  const closeAndRestoreFocus = useCallback(() => {
    restoreFocusRef.current = true;
    setDrawerOpen(false);
  }, []);

  /**
   * Keep Tab inside the drawer.
   *
   * `inert` on the background already removes everything behind the
   * overlay from the tab order, but at the ends of the drawer's own list
   * focus would still escape to the browser's chrome and come back at the
   * document's start. Wrapping explicitly keeps a keyboard user inside the
   * modal, which is what `aria-modal` promises.
   */
  const onDrawerKeyDown = useCallback((event: React.KeyboardEvent) => {
    if (event.key !== "Tab") return;
    const drawer = drawerRef.current;
    if (!drawer) return;

    const focusable = Array.from(
      drawer.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      ),
    );
    if (focusable.length === 0) return;

    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    const active = document.activeElement;

    if (event.shiftKey && active === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }, []);

  // Escape closes the drawer, and focus returns to the control that opened
  // it -- otherwise a keyboard user is left focused on a hidden element.
  useEffect(() => {
    if (!drawerOpen) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") closeAndRestoreFocus();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen, closeAndRestoreFocus]);

  // Move focus into the drawer when it opens, so the next Tab lands inside
  // it rather than continuing through the page behind it; and hand it back
  // to the opener once the drawer -- and the background's `inert` -- is gone.
  useEffect(() => {
    if (drawerOpen) {
      closeButtonRef.current?.focus();
      return;
    }
    if (restoreFocusRef.current) {
      restoreFocusRef.current = false;
      menuButtonRef.current?.focus();
    }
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
        ref={drawerRef}
        onKeyDown={drawerOpen ? onDrawerKeyDown : undefined}
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 max-w-[85vw] flex-col border-r border-border bg-card",
          "transition-transform duration-200 ease-in-out lg:translate-x-0",
          drawerOpen ? "translate-x-0" : "-translate-x-full",
        )}
        // The sidebar is permanent furniture on desktop; only the mobile
        // drawer is a dialog, so the role is applied only while it is one.
        {...(drawerOpen ? { role: "dialog", "aria-modal": true } : {})}
        aria-label="Main navigation"
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-6">
          <Image src="/brand/victory-ai-logo.png" alt="Victory AI" width={181} height={32} priority unoptimized
            className="h-8 w-auto" />
          <button
            ref={closeButtonRef}
            type="button"
            onClick={closeAndRestoreFocus}
            className="border-0 bg-transparent rounded-md p-1 text-secondary-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:hidden"
            aria-label="Close navigation"
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>

        <nav
          className="flex flex-1 flex-col gap-1 overflow-y-auto px-3 py-6"
          aria-label="Main navigation"
        >
          <p className="mb-2 px-3 text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
            Menu
          </p>
          {navItems.map((item) => {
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

        {/*
          `text-muted-foreground` (#64748b) measures 3.6:1 against the
          sidebar and fails WCAG AA for normal text. Found by the A12C
          axe pass, which audits the whole page including this shell;
          the one-token change here fixes it everywhere this footer
          appears. The token itself remains below AA wherever else it
          carries text -- recorded as a finding, not fixed here.
        */}
        <p className="border-t border-border px-6 py-4 text-xs text-secondary-foreground">
          Decision support, not a profit guarantee.
        </p>
      </aside>

      {/*
        `inert` is the native way to take the page behind a modal out of
        the tab order and out of the accessibility tree at once, so no
        focus-trap dependency is needed. It is applied only while the
        mobile drawer is open, which never happens at `lg` and above.
      */}
      <div
        className="flex min-h-screen min-w-0 flex-1 flex-col lg:pl-64"
        inert={drawerOpen}
      >
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-border bg-card/80 px-4 backdrop-blur-sm lg:hidden">
          <button
            ref={menuButtonRef}
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open navigation"
            aria-expanded={drawerOpen}
            aria-controls="vs-sidebar"
            className="border-0 bg-transparent rounded-md p-1 text-secondary-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Menu size={20} aria-hidden="true" />
          </button>
          <Image src="/brand/victory-ai-emblem.png" alt="Victory AI" width={40} height={28} unoptimized
            className="h-7 w-auto" />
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
