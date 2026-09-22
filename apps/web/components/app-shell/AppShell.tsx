"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV_ITEMS = [
  { href: "/", label: "Analisis" },
  { href: "/signal-ai", label: "Signal AI" },
  { href: "/chart-review", label: "Review Chart" },
  { href: "/history", label: "Riwayat" },
  { href: "/scanner", label: "Scanner" },
];

const FUTURE_ITEMS: { label: string }[] = [];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="vs-shell">
      <header className="vs-header">
        <div className="vs-header__inner">
          <div className="vs-brand">
            <span className="vs-brand__name">VSignal</span>
            <span className="vs-brand__tag">Trading Decision Support</span>
          </div>
          <nav className="vs-nav" aria-label="Navigasi utama">
            {NAV_ITEMS.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="vs-nav__link"
                data-active={pathname === item.href}
                aria-current={pathname === item.href ? "page" : undefined}
              >
                {item.label}
              </Link>
            ))}
            {FUTURE_ITEMS.map((item) => (
              <span
                key={item.label}
                className="vs-nav__link"
                aria-disabled="true"
              >
                {item.label}
              </span>
            ))}
          </nav>
        </div>
      </header>

      <main className="vs-main" id="main-content">
        {children}
      </main>

      <nav className="vs-bottom-nav" aria-label="Navigasi utama (mobile)">
        {NAV_ITEMS.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className="vs-bottom-nav__link"
            data-active={pathname === item.href}
            aria-current={pathname === item.href ? "page" : undefined}
          >
            {item.label}
          </Link>
        ))}
        {FUTURE_ITEMS.map((item) => (
          <span
            key={item.label}
            className="vs-bottom-nav__link"
            aria-disabled="true"
          >
            {item.label}
          </span>
        ))}
      </nav>
    </div>
  );
}
