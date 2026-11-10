import { afterEach, describe, expect, it } from "vitest";
import { proxy, config } from "../../proxy";

afterEach(() => {
  delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
  delete process.env.VSIGNAL_PERFORMANCE_SHOWCASE;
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
