import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { AppShell } from "../components/app-shell/AppShell";

/**
 * Self-hosted by Next at build time rather than fetched at runtime. The
 * Figma export pulls both families from a third-party font CDN with a CSS
 * `@import`, which adds a render-blocking cross-origin request to every
 * page load; `next/font` inlines them into the build instead.
 */
const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-inter",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "VSignal — Trading Decision Support",
  description:
    "Analisis pasar, Technical Bias, skenario risiko, dan penjelasan AI berbasis data backend yang terstruktur.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="id" className={`${inter.variable} ${jetbrainsMono.variable}`}>
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
