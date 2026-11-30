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
const NAV = ["Analysis", "Signal AI", "Scanner", "History", "Chart Review"];

function renderShell(path: string, performanceEnabled?: boolean) {
  pathname.value = path;
  return render(
    <AppShell performanceEnabled={performanceEnabled}>
      <p>konten</p>
    </AppShell>,
  );
}

function nav(): HTMLElement {
  return screen.getByRole("navigation", { name: "Main navigation" });
}

describe("AppShell", () => {
  it("uses Indonesian for the workspace and account without relabeling English pages", () => {
    const view = renderShell("/gold");
    expect(document.documentElement.lang).toBe("id");
    view.unmount();
    renderShell("/account");
    expect(document.documentElement.lang).toBe("id");
    cleanup();
    renderShell("/scanner");
    expect(document.documentElement.lang).toBe("en");
  });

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
    ["/", "Analysis"],
    ["/signal-ai", "Signal AI"],
    ["/chart-review", "Chart Review"],
    ["/history", "History"],
    ["/scanner", "Scanner"],
    // D142: a nested history route still belongs to the History section.
    ["/history/abc-123", "History"],
    ["/history/some/deeper/path", "History"],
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
    // boundary, so it must not activate History -- and `/` must not be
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
    // Sidebar lockup and mobile-header emblem are images named for the product.
    const logos = screen.getAllByRole("img", { name: "Victory AI" });
    expect(logos.map((img) => img.getAttribute("src"))).toEqual(
      expect.arrayContaining(["/brand/victory-ai-logo.png", "/brand/victory-ai-emblem.png"]));
    expect(screen.getByRole("main")).toHaveTextContent("konten");
  });

  describe("mobile drawer", () => {
    it("opens, closes on navigation, and restores focus on Escape", async () => {
      renderShell("/");
      const open = screen.getByRole("button", { name: "Open navigation" });
      expect(open).toHaveAttribute("aria-expanded", "false");

      await userEvent.click(open);
      expect(open).toHaveAttribute("aria-expanded", "true");
      // Focus moves into the drawer, so the next Tab stays inside it.
      expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "Close navigation" }),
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

    it("makes the page behind it non-focusable while open", async () => {
      renderShell("/");
      const background = document.querySelector<HTMLElement>(
        "[data-testid='vs-shell-content'], .lg\\:pl-64",
      );
      expect(background).not.toBeNull();
      // Closed: the page behind is ordinary, focusable content.
      expect(background).not.toHaveAttribute("inert");

      await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));
      // Open: `inert` removes it from the tab order and the a11y tree, so
      // `aria-modal` is not a claim the markup fails to keep.
      expect(background).toHaveAttribute("inert");

      await userEvent.keyboard("{Escape}");
      expect(background).not.toHaveAttribute("inert");
    });

    it("wraps Tab and Shift+Tab within the drawer's own controls", async () => {
      renderShell("/");
      await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));

      const drawer = document.getElementById("vs-sidebar");
      expect(drawer).not.toBeNull();
      const focusable = Array.from(
        drawer!.querySelectorAll<HTMLElement>("a[href], button:not([disabled])"),
      );
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      expect(first).toBe(screen.getByRole("button", { name: "Close navigation" }));

      // Forward from the last control wraps to the first, rather than
      // escaping into the page behind the overlay.
      last.focus();
      await userEvent.tab();
      expect(document.activeElement).toBe(first);

      // And backwards from the first wraps to the last.
      await userEvent.tab({ shift: true });
      expect(document.activeElement).toBe(last);
    });

    it("is a dialog only while it is a drawer", async () => {
      renderShell("/");
      // On desktop the sidebar is permanent furniture, not a dialog.
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

      await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));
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

  /**
   * A12C: the Performance entry exists only where the surface does.
   *
   * The link's absence is cosmetic -- `/performance` is a framework 404
   * when the gate is off -- but a navigation entry pointing at a 404
   * would be a control that does nothing, so it is gated too.
   */
  it("omits the Performance entry by default", () => {
    renderShell("/");
    expect(
      within(nav())
        .getAllByRole("link")
        .map((link) => link.textContent),
    ).toEqual(NAV);
    expect(
      within(nav()).queryByRole("link", { name: "Performance" }),
    ).not.toBeInTheDocument();
  });

  it("adds exactly one Performance entry when the surface is enabled", () => {
    renderShell("/", true);
    expect(
      within(nav())
        .getAllByRole("link")
        .map((link) => link.textContent),
    ).toEqual([...NAV, "Performance"]);
  });

  it("marks the Performance entry current on its own route", () => {
    renderShell("/performance", true);
    const link = within(nav()).getByRole("link", { name: "Performance" });
    expect(link).toHaveAttribute("aria-current", "page");
    expect(link).toHaveAttribute("href", "/performance");
  });
});
