import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Aviator Analysis Platform",
  description: "Monitoring, fairness verification, and strategy simulation for Aviator round data.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
