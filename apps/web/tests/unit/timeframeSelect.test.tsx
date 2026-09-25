import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TimeframeSelect } from "../../components/ui/TimeframeSelect";

afterEach(cleanup);

const OPTIONS = [
  { value: "M15", label: "M15" },
  { value: "H1", label: "H1" },
  { value: "H4", label: "H4" },
];

function chips() {
  return within(screen.getByRole("radiogroup", { name: "Timeframe" })).getAllByRole(
    "radio",
  );
}

describe("TimeframeSelect", () => {
  it("shows every verified interval at a glance", () => {
    render(
      <TimeframeSelect id="tf" value="H1" options={OPTIONS} onChange={() => {}} />,
    );
    expect(chips().map((chip) => chip.textContent)).toEqual(["M15", "H1", "H4"]);
    expect(
      chips().map((chip) => chip.getAttribute("aria-checked")),
    ).toEqual(["false", "true", "false"]);
  });

  it("is a single tab stop, held by the selected chip", () => {
    render(
      <TimeframeSelect id="tf" value="H1" options={OPTIONS} onChange={() => {}} />,
    );
    // Otherwise a keyboard user Tabs through every interval to reach
    // Analyze, and lands on a chip that is not the selected one.
    expect(chips().map((chip) => chip.getAttribute("tabindex"))).toEqual([
      "-1",
      "0",
      "-1",
    ]);
  });

  it("moves and commits with arrow keys, wrapping at both ends", async () => {
    const onChange = vi.fn();
    render(
      <TimeframeSelect id="tf" value="H1" options={OPTIONS} onChange={onChange} />,
    );

    chips()[1].focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenLastCalledWith("H4");

    await userEvent.keyboard("{ArrowLeft}");
    expect(onChange).toHaveBeenLastCalledWith("M15");
  });

  it("commits on click", async () => {
    const onChange = vi.fn();
    render(
      <TimeframeSelect id="tf" value="H1" options={OPTIONS} onChange={onChange} />,
    );
    await userEvent.click(chips()[2]);
    expect(onChange).toHaveBeenCalledWith("H4");
  });

  it("locks every chip when the market has a single verified interval", async () => {
    const onChange = vi.fn();
    render(
      <TimeframeSelect
        id="tf"
        value="M15"
        options={[{ value: "M15", label: "M15" }]}
        onChange={onChange}
        disabled
      />,
    );
    const only = chips();
    expect(only).toHaveLength(1);
    expect(only[0]).toBeDisabled();

    only[0].focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(onChange).not.toHaveBeenCalled();
  });
});
