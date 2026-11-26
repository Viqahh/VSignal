import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Performance } from "../../app/account/workspace/Performance";
import type { Dashboard } from "../../app/account/types";

const figures = { trades: 1, win_rate_pct: 0, expectancy_r: -1, profit_factor: 0, max_drawdown_r: 1 };
const row = { baseline: figures, candidate: { ...figures, name: "MTF Breakout" }, candidate_oos: figures };
const archived = { baseline_2022_2025: figures, best_rejected: { pooled_oos: figures } };
const research = { corrected: { source: "Karantina data", timeframes: { M15: row, H1: row } }, timeframes: { M15: archived, H1: archived } };

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("opens on account trading results and separates corrected research and unavailable shadow", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ state: "UNAVAILABLE", integrity: "UNAVAILABLE", backup: "UNAVAILABLE" }), { status: 200 })));
  const dashboard = {
    account_id: "a".repeat(32), broker_accounts: [{ id: "a".repeat(32), label: "Akun Demo", active: true }],
    switch_blockers: [], execution: { orders: [] },
    performance: { analytics: { "MT5_DEMO:ALL:ALL": { closed_trades: 0, net: "0.00", win_rate: null, profit_factor: null, max_drawdown: null, curve: [] } },
      history: [], research },
  } as unknown as Dashboard;
  render(<Performance dashboard={dashboard} busy={false} act={vi.fn()} />);
  expect(screen.getByRole("tab", { name: "Trading Performance" })).toHaveAttribute("aria-selected", "true");
  expect(document.getElementById("performance-panel-research")).toHaveClass("hidden");
  expect(screen.getByText("RR aktual rata-rata")).toBeInTheDocument();
  expect(screen.getAllByText("Belum tersedia").length).toBeGreaterThan(1);
  fireEvent.click(screen.getByRole("tab", { name: "Strategy Research" }));
  expect(document.getElementById("performance-panel-trading")).toHaveClass("hidden");
  expect(screen.getByText("Backtest historis · data terkoreksi")).toBeInTheDocument();
  expect(screen.getByText(/Koreksi: 83 hari/)).toBeInTheDocument();
  await waitFor(() => expect(screen.getByText("Data shadow tidak tersedia untuk akun atau perangkat ini.")).toBeInTheDocument());
});
