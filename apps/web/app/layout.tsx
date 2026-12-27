import type { Metadata } from "next";
import { Figtree } from "next/font/google";
import "./globals.css";

const figtree = Figtree({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: "RiskLens — Portfolio Risk Research Desk",
  description:
    "Market-risk research platform for NSE stocks and ETFs: Value at Risk, Expected Shortfall (Historical, Normal, EWMA, FHS), Basel traffic light, Acerbi-Szekely ES backtests, and historical/hypothetical stress testing.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={figtree.variable}>
      <body className="font-sans antialiased min-h-screen bg-[var(--bg)] text-[var(--text)]">
        {children}
      </body>
    </html>
  );
}
