import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "../components/app-shell/AppShell";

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
    <html lang="id">
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
