import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "RiskLens — Portfolio Risk Analytics & Stress Testing",
  description:
    "Interactive market-risk analytics platform for NSE stocks & ETFs: VaR, Expected Shortfall (Historical, Normal, EWMA, FHS), Basel traffic light, Acerbi–Szekely ES backtests, and historical/hypothetical stress testing.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="font-sans antialiased min-h-screen">{children}</body>
    </html>
  );
}
