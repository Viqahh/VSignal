import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { AppShell } from "../../components/app-shell/AppShell";

const pathname = vi.hoisted(() => ({ value: "/" }));
vi.mock("next/navigation", () => ({ usePathname: () => pathname.value }));

afterEach(() => {
  cleanup();
});

const NAV = ["Analisis", "Signal AI", "Review Chart", "Riwayat", "Scanner"];

describe("AppShell", () => {
  it("keeps the accepted primary navigation, on desktop and mobile", () => {
    pathname.value = "/";
    render(
      <AppShell>
        <p>konten</p>
      </AppShell>,
    );

    const desktop = screen.getByRole("navigation", { name: "Navigasi utama" });
    expect(
      within(desktop)
        .getAllByRole("link")
        .map((a) => a.textContent),
    ).toEqual(NAV);

    const mobile = screen.getByRole("navigation", {
      name: "Navigasi utama (mobile)",
    });
    expect(
      within(mobile)
        .getAllByRole("link")
        .map((a) => a.textContent),
    ).toEqual(NAV);
  });

  it("marks the active page in a way that does not depend on colour", () => {
    pathname.value = "/signal-ai";
    render(
      <AppShell>
        <p>konten</p>
      </AppShell>,
    );

    // aria-current is the non-visual signal; both navs carry it.
    const current = screen.getAllByRole("link", { current: "page" });
    expect(current).toHaveLength(2);
    for (const link of current) {
      expect(link).toHaveTextContent("Signal AI");
    }
    // Every other destination is explicitly not current.
    const others = screen
      .getAllByRole("link")
      .filter((link) => !link.textContent?.includes("Signal AI"));
    expect(others).toHaveLength(8);
    for (const link of others) {
      expect(link).not.toHaveAttribute("aria-current");
    }
  });

  it("renders the restrained brand and a main landmark", () => {
    pathname.value = "/";
    render(
      <AppShell>
        <p>konten</p>
      </AppShell>,
    );
    expect(screen.getByText("VSignal")).toBeInTheDocument();
    expect(screen.getByText("Trading Decision Support")).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveTextContent("konten");
  });
});
