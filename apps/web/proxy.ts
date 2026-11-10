import { NextResponse } from "next/server";
import { performanceMode } from "./lib/server/performanceGate";

// loading.tsx streams before the page can throw notFound(), making its
// unavailable response a soft 404. Refuse before streaming starts.
export function proxy() {
  return performanceMode() === "off"
    ? new Response(null, { status: 404 })
    : NextResponse.next();
}

export const config = { matcher: "/performance/:path*" };
