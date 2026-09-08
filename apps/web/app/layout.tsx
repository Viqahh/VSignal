import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VSignal",
  description:
    "VSignal — research-first trading-signal platform. Project foundation (Phase 1).",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
