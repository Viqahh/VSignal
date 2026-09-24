import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AppShell } from "../../components/app-shell/AppShell";

const pathname = vi.hoisted(() => ({ value: "/" }));
vi.mock("next/navigation", () => ({ usePathname: () => pathname.value }));

afterEach(() => {
  cleanup();
});

/** Figma sidebar order. */
const NAV = ["Analisis", "Signal AI", "Scanner", "Riwayat", "Review Chart"];

function renderShell(path: string) {
  pathname.value = path;
  return render(
    <AppShell>
      <p>konten</p>
    </AppShell>,
  );
}

function nav(): HTMLElement {
  return screen.getByRole("navigation", { name: "Navigasi utama" });
}

describe("AppShell", () => {
  it("keeps every accepted destination in one navigation", () => {
    renderShell("/");
    expect(
      within(nav())
        .getAllByRole("link")
        .map((link) => link.textContent),
    ).toEqual(NAV);
  });

  it("uses a single navigation on desktop and mobile", () => {
    renderShell("/");
    // D163G replaced the duplicated desktop nav + mobile bottom bar with
    // one sidebar that becomes a drawer. One list of destinations means the
    // two can no longer drift apart.
    expect(screen.getAllByRole("navigation")).toHaveLength(1);
    expect(screen.getAllByRole("link")).toHaveLength(NAV.length);
  });

  it.each([
    ["/", "Analisis"],
    ["/signal-ai", "Signal AI"],
    ["/chart-review", "Review Chart"],
    ["/history", "Riwayat"],
    ["/scanner", "Scanner"],
    // D142: a nested history route still belongs to the Riwayat section.
    ["/history/abc-123", "Riwayat"],
    ["/history/some/deeper/path", "Riwayat"],
  ])("marks exactly one item current at %s", (path, expected) => {
    renderShell(path);
    expect(
      within(nav())
        .getAllByRole("link", { current: "page" })
        .map((link) => link.textContent),
    ).toEqual([expected]);
  });

  it("does not let a sibling path claim a section", () => {
    // `/history-other` shares a prefix with `/history` but not a segment
    // boundary, so it must not activate Riwayat -- and `/` must not be
    // activated by every route either.
    renderShell("/history-other");
    expect(screen.queryAllByRole("link", { current: "page" })).toHaveLength(0);
  });

  it("marks the active page in a way that does not depend on colour", () => {
    renderShell("/signal-ai");

    const current = screen.getAllByRole("link", { current: "page" });
    expect(current).toHaveLength(1);
    expect(current[0]).toHaveTextContent("Signal AI");

    for (const link of screen
      .getAllByRole("link")
      .filter((link) => !link.textContent?.includes("Signal AI"))) {
      expect(link).not.toHaveAttribute("aria-current");
    }
  });

  it("renders the brand and a main landmark", () => {
    renderShell("/");
    // The brand splits its accent letter into its own element, so the name
    // is asserted on rendered text rather than a single text node.
    expect(document.body.textContent).toContain("VSignal");
    expect(screen.getByRole("main")).toHaveTextContent("konten");
  });

  describe("mobile drawer", () => {
    it("opens, closes on navigation, and restores focus on Escape", async () => {
      renderShell("/");
      const open = screen.getByRole("button", { name: "Buka navigasi" });
      expect(open).toHaveAttribute("aria-expanded", "false");

      await userEvent.click(open);
      expect(open).toHaveAttribute("aria-expanded", "true");
      // Focus moves into the drawer, so the next Tab stays inside it.
      expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "Tutup navigasi" }),
      );

      // Escape dismisses and hands focus back to the control that opened it.
      await userEvent.keyboard("{Escape}");
      expect(open).toHaveAttribute("aria-expanded", "false");
      expect(document.activeElement).toBe(open);

      // Following a link closes the drawer too.
      await userEvent.click(open);
      expect(open).toHaveAttribute("aria-expanded", "true");
      await userEvent.click(within(nav()).getByRole("link", { name: "Scanner" }));
      expect(open).toHaveAttribute("aria-expanded", "false");
    });

    it("is a dialog only while it is a drawer", async () => {
      renderShell("/");
      // On desktop the sidebar is permanent furniture, not a dialog.
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

      await userEvent.click(screen.getByRole("button", { name: "Buka navigasi" }));
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });
  });

  it("ships no fabricated data-health or account widget", () => {
    renderShell("/");
    const shell = screen.getByRole("main").ownerDocument.body.textContent ?? "";
    // The Figma prototype's "Market Data: Fresh / Binance / OANDA Agg /
    // <100ms lag" popover and its User/Settings entries were mock: VSignal
    // exposes no global data-health endpoint and no account surface.
    for (const fabricated of [
      "Market Data",
      "OANDA",
      "lag",
      "Data Connection Status",
      "Settings",
    ]) {
      expect(shell).not.toContain(fabricated);
    }
    expect(
      screen.queryByRole("button", { name: /settings|akun|profil/i }),
    ).not.toBeInTheDocument();
  });
});
