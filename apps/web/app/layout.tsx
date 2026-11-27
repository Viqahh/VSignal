import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { AppShell } from "../components/app-shell/AppShell";
import { performanceMode } from "../lib/server/performanceGate";

/**
 * Self-hosted from `app/fonts/` rather than fetched at runtime *or* pulled
 * through `next/font/google` at build time. The Figma export pulls both
 * families from a third-party font CDN with a CSS `@import`, which adds a
 * render-blocking cross-origin request to every page load. `next/font/google`
 * removed that, but resolved the font files through a Turbopack-internal
 * import map that intermittently failed to parse the query it had itself
 * generated, so the production build could fail on commits that never
 * touched this app. `next/font/local` reads the bytes from the repository,
 * so the build touches no network at all.
 *
 * These are the same static instances Google Fonts served for these exact
 * weights, so typography is unchanged -- see `app/fonts/README.md` for
 * upstream versions, licenses and why the Inter variable file is
 * deliberately not used.
 */
const inter = localFont({
  src: [
    { path: "./fonts/Inter-Regular.woff2", weight: "400", style: "normal" },
    { path: "./fonts/Inter-Medium.woff2", weight: "500", style: "normal" },
    { path: "./fonts/Inter-SemiBold.woff2", weight: "600", style: "normal" },
    { path: "./fonts/Inter-Bold.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-inter",
  display: "swap",
});

const jetbrainsMono = localFont({
  src: [
    {
      path: "./fonts/JetBrainsMono-Regular.woff2",
      weight: "400",
      style: "normal",
    },
    {
      path: "./fonts/JetBrainsMono-Medium.woff2",
      weight: "500",
      style: "normal",
    },
  ],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Victory AI — Trading Decision Support",
  description:
    "Market analysis, technical signals, risk scenarios, and AI explanations grounded in structured backend data.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={`${inter.variable} ${jetbrainsMono.variable}`}>
      <body>
        {/*
          The A12C gate is read here, on the server, and passed down: the
          shell is a Client Component and must never see the flag's
          source. Off by default, so the Performance entry is absent
          unless an operator enabled the surface in this process's
          environment.
        */}
        <AppShell performanceEnabled={performanceMode() !== "off"} goldEnabled={process.env.VSIGNAL_LOCAL_GOLD_ENABLED === "true" || process.env.VSIGNAL_PLATFORM_ENABLED === "true"} platformEnabled={process.env.VSIGNAL_PLATFORM_ENABLED === "true"}>
          {children}
        </AppShell>
      </body>
    </html>
  );
}
