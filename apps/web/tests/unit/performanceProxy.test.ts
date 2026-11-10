import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { proxy, config } from "../../proxy";

const originalUi = process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
const originalShowcase = process.env.VSIGNAL_PERFORMANCE_SHOWCASE;

beforeEach(() => {
  delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
  delete process.env.VSIGNAL_PERFORMANCE_SHOWCASE;
});

afterEach(() => {
  if (originalUi === undefined) delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
  else process.env.VSIGNAL_PERFORMANCE_UI_ENABLED = originalUi;
  if (originalShowcase === undefined) delete process.env.VSIGNAL_PERFORMANCE_SHOWCASE;
  else process.env.VSIGNAL_PERFORMANCE_SHOWCASE = originalShowcase;
});

describe("Performance pre-stream gate", () => {
  it("returns a real HTTP 404 with both modes off", () => {
    expect(config.matcher).toBe("/performance/:path*");
    expect(proxy().status).toBe(404);
  });

  it("allows only explicitly selected process modes through to the page gate", () => {
    process.env.VSIGNAL_PERFORMANCE_UI_ENABLED = "true";
    expect(proxy().status).toBe(200);
    process.env.VSIGNAL_PERFORMANCE_SHOWCASE = "true";
    expect(proxy().status).toBe(404);
    delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
    expect(proxy().status).toBe(200);
  });
});
