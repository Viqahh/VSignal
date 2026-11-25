import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  // The owner-local runtime runs `next dev`; its badge covered page controls.
  devIndicators: false,
  /*
    The build output directory, overridable by environment.

    Defaults to Next's own `.next`, so nothing changes for a normal
    build or deployment. The A12E end-to-end suite needs a *second*
    production build -- one made with the showcase flag on and the
    authorized flag off -- to prove the preview deployment on its own
    terms rather than on the first build's baked-in state, and two
    builds cannot share one output directory.
  */
  distDir: process.env.VSIGNAL_DIST_DIR || ".next",
};

export default nextConfig;
