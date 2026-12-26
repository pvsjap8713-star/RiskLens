"use client";

import { useCallback, useEffect, useState } from "react";
import { LayoutDashboard, TrendingUp, ShieldAlert, Zap, CheckCircle2, BookOpen } from "lucide-react";
import type { BacktestPayload, DataStatus, PortfolioPayload, SymbolEntry, TabId } from "@/lib/types";
import { Sidebar } from "./Sidebar";
import { OverviewTab } from "./OverviewTab";
import { PerformanceTab } from "./PerformanceTab";
import { VarEsTab } from "./VarEsTab";
import { StressTab } from "./StressTab";
import { BacktestTab } from "./BacktestTab";
import { MethodTab } from "./MethodTab";

const TABS: { id: TabId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "performance", label: "Performance", icon: TrendingUp },
  { id: "var-es", label: "VaR & ES", icon: ShieldAlert },
  { id: "stress", label: "Stress Tests", icon: Zap },
  { id: "backtest", label: "Backtesting", icon: CheckCircle2 },
  { id: "method", label: "Method & Reports", icon: BookOpen },
];

function equalPct(tickers: string[]): Record<string, number> {
  const share = Math.round((100 / tickers.length) * 100) / 100;
  const out: Record<string, number> = {};
  tickers.forEach((t, i) => {
    out[t] = i === tickers.length - 1 ? Math.round((100 - share * (tickers.length - 1)) * 100) / 100 : share;
  });
  return out;
}

function sameDraft(
  draft: Record<string, number>,
  applied: Record<string, number>,
  draftRfPct: number,
  appliedRfDec: number,
): boolean {
  const dk = Object.keys(draft);
  const ak = Object.keys(applied);
  if (dk.length !== ak.length) return false;
  if (Math.abs(draftRfPct / 100 - appliedRfDec) > 1e-6) return false;
  return dk.every((k) => k in applied && Number.isFinite(draft[k]) && Math.abs(draft[k] - applied[k]) < 1e-4);
}

export function RiskLensApp() {
  const [status, setStatus] = useState<DataStatus | null>(null);
  const [draftWeights, setDraftWeights] = useState<Record<string, number>>({});
  const [draftNames, setDraftNames] = useState<Record<string, string>>({});
  const [appliedWeights, setAppliedWeights] = useState<Record<string, number>>({});
  const [riskFreePct, setRiskFreePct] = useState(6.5);
  const [appliedRf, setAppliedRf] = useState(0.065);

  const [portfolio, setPortfolio] = useState<PortfolioPayload | null>(null);
  const [backtest, setBacktest] = useState<BacktestPayload | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("overview");

  const [loading, setLoading] = useState(true);
  const [costLoading, setCostLoading] = useState(false);
  const [btLoading, setBtLoading] = useState(false);
  const [sidebarError, setSidebarError] = useState<string | null>(null);
  const [btError, setBtError] = useState<string | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);

  const fetchAnalysis = useCallback(async (weightsPct: Record<string, number>, rfDecimal: number, costBps = 0) => {
    const res = await fetch("/api/v1/portfolio/analyse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ weights: weightsPct, riskFreeRate: rfDecimal, costBps }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: `API error ${res.status}` }));
      throw new Error(err.detail || "Failed to calculate portfolio.");
    }
    return (await res.json()) as PortfolioPayload;
  }, []);

  const fetchBacktest = useCallback(async (weightsPct: Record<string, number>) => {
    setBtLoading(true);
    setBtError(null);
    try {
      const res = await fetch("/api/v1/portfolio/backtest", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ weights: weightsPct }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `API error ${res.status}` }));
        throw new Error(err.detail || "Backtest failed.");
      }
      setBacktest((await res.json()) as BacktestPayload);
    } catch (err) {
      setBtError(err instanceof Error ? err.message : "Backtest failed.");
    } finally {
      setBtLoading(false);
    }
  }, []);

  useEffect(() => {
    async function boot() {
      setLoading(true);
      setBootError(null);
      try {
        const res = await fetch("/api/v1/data/status");
        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: `Status error ${res.status}` }));
          throw new Error(err.detail || "Could not load data status.");
        }
        const st = (await res.json()) as DataStatus;
        setStatus(st);
        setDraftWeights(st.defaultWeights);
        setDraftNames(st.displayNames);
        setAppliedWeights(st.defaultWeights);
        setRiskFreePct(Number((st.defaultRiskFreeRate * 100).toFixed(2)));
        setAppliedRf(st.defaultRiskFreeRate);

        const analysed = await fetchAnalysis(st.defaultWeights, st.defaultRiskFreeRate, 0);
        setPortfolio(analysed);
        // Pre-load verified Stage 4 baseline backtest for default 5-asset portfolio
        void fetchBacktest(st.defaultWeights);
      } catch (err) {
        setBootError(err instanceof Error ? err.message : "Failed to initialize RiskLens API.");
      } finally {
        setLoading(false);
      }
    }
    void boot();
  }, [fetchAnalysis, fetchBacktest]);

  const hasPendingChanges =
    Object.keys(appliedWeights).length > 0 && !sameDraft(draftWeights, appliedWeights, riskFreePct, appliedRf);

  function handleChangeWeight(ticker: string, value: number) {
    setDraftWeights((prev) => ({ ...prev, [ticker]: value }));
    setSidebarError(null);
  }

  function handleRemoveTicker(ticker: string) {
    setDraftWeights((prev) => {
      const next = { ...prev };
      delete next[ticker];
      return next;
    });
    setSidebarError(null);
  }

  function handleAddSymbol(entry: SymbolEntry) {
    const tk = `${entry.symbol}.NS`;
    setDraftNames((prev) => ({ ...prev, [tk]: entry.name }));
    setDraftWeights((prev) => ({ ...prev, [tk]: 0 }));
    setSidebarError(null);
  }

  function handleEqualWeights() {
    setDraftWeights((prev) => equalPct(Object.keys(prev)));
    setSidebarError(null);
  }

  function handleResetDefault() {
    if (!status) return;
    setDraftWeights({ ...status.defaultWeights });
    setDraftNames((prev) => ({ ...prev, ...status.displayNames }));
    setRiskFreePct(Number((status.defaultRiskFreeRate * 100).toFixed(2)));
    setSidebarError(null);
  }

  async function handleApply() {
    setSidebarError(null);
    setLoading(true);
    try {
      const rfDec = riskFreePct / 100;
      const analysed = await fetchAnalysis(draftWeights, rfDec, portfolio?.meta.costBps ?? 0);
      setPortfolio(analysed);
      setAppliedWeights({ ...draftWeights });
      setAppliedRf(rfDec);
      if (analysed.meta.isDefaultPortfolio) {
        void fetchBacktest(draftWeights);
      } else {
        // Strict isolation: never leave the default baseline attached to a custom portfolio.
        setBacktest(null);
        setBtError(null);
      }
    } catch (err) {
      // Retain last valid portfolio on screen!
      setSidebarError(err instanceof Error ? err.message : "Invalid portfolio.");
    } finally {
      setLoading(false);
    }
  }

  async function handleRefetchCost(bps: number) {
    if (!portfolio) return;
    setCostLoading(true);
    setSidebarError(null);
    try {
      const analysed = await fetchAnalysis(appliedWeights, appliedRf, bps);
      setPortfolio(analysed);
    } catch (err) {
      setSidebarError(err instanceof Error ? err.message : "Failed to update transaction costs.");
    } finally {
      setCostLoading(false);
    }
  }

  return (
    <div className="flex flex-col lg:flex-row min-h-screen">
      <Sidebar
        status={status}
        draftWeights={draftWeights}
        draftNames={draftNames}
        hasPendingChanges={hasPendingChanges}
        riskFreePct={riskFreePct}
        loading={loading}
        error={sidebarError}
        onChangeWeight={handleChangeWeight}
        onRemoveTicker={handleRemoveTicker}
        onAddSymbol={handleAddSymbol}
        onEqualWeights={handleEqualWeights}
        onResetDefault={handleResetDefault}
        onChangeRf={(pct) => {
          setRiskFreePct(pct);
          setSidebarError(null);
        }}
        onApply={handleApply}
      />

      <main className="flex-1 min-w-0 flex flex-col">
        {/* Top bar */}
        <header className="bg-white border-b border-[var(--border)] px-6 py-4 sticky top-0 z-20">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-lg font-bold text-[#10203c] tracking-tight">
                {portfolio?.meta.isDefaultPortfolio === false
                  ? "Custom Portfolio Risk Analysis"
                  : "Original 5-Asset Demonstration Portfolio"}
              </h1>
              <p className="text-xs text-[var(--muted)] mt-0.5">
                {portfolio
                  ? `${portfolio.holdings.map((h) => `${h.symbol} ${(h.weight * 100).toFixed(0)}%`).join(" · ")} · Snapshot ${portfolio.meta.firstDate} to ${portfolio.meta.dataThrough}`
                  : "Loading real validated NSE market data from Neon Postgres..."}
              </p>
            </div>
            <div className="flex items-center gap-2 text-[11px] flex-wrap">
              {hasPendingChanges && (
                <span className="rounded-full bg-amber-100 border border-amber-300 px-2.5 py-1 font-semibold text-amber-900">
                  Pending edits (not applied)
                </span>
              )}
              <span className="rounded-full bg-blue-50 border border-blue-200 px-2.5 py-1 font-medium text-[#1b64be]">
                {status?.provider ?? "Yahoo Finance"} · NSE-verified
              </span>
              <span className="hidden sm:inline rounded-full bg-amber-50 border border-amber-200 px-2.5 py-1 font-medium text-amber-800">
                Historical snapshot · Not advice
              </span>
            </div>
          </div>

          {hasPendingChanges && portfolio && (
            <div className="mt-2.5 rounded-md bg-amber-50 border border-amber-200 px-3 py-1.5 text-xs text-amber-900 flex flex-wrap items-center justify-between gap-2">
              <span>
                <strong>Results below reflect the last applied portfolio:</strong>{" "}
                {portfolio.holdings.map((h) => `${h.symbol} ${(h.weight * 100).toFixed(0)}%`).join(" · ")}. Pending
                sidebar edits have not been applied.
              </span>
            </div>
          )}

          <nav className="flex gap-1 mt-3 overflow-x-auto pb-0.5">
            {TABS.map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold whitespace-nowrap transition cursor-pointer ${
                    active
                      ? "bg-[#10203c] text-white"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {tab.label}
                </button>
              );
            })}
          </nav>
        </header>

        <section className="p-6 max-w-[1440px] w-full mx-auto flex-1">
          {bootError && (
            <div className="card p-6 border-red-200 bg-red-50 text-red-800 text-sm">
              <strong>Could not connect to RiskLens API:</strong> {bootError}
            </div>
          )}

          {!portfolio && !bootError && (
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4 animate-pulse">
              {[...Array(6)].map((_, i) => (
                <div key={i} className="card h-[126px] bg-slate-100/80" />
              ))}
            </div>
          )}

          {portfolio && (
            <>
              {activeTab === "overview" && <OverviewTab data={portfolio} />}
              {activeTab === "performance" && (
                <PerformanceTab data={portfolio} onRefetchWithCost={handleRefetchCost} costLoading={costLoading} />
              )}
              {activeTab === "var-es" && <VarEsTab data={portfolio} />}
              {activeTab === "stress" && <StressTab data={portfolio} />}
              {activeTab === "backtest" && (
                <BacktestTab
                  data={portfolio}
                  backtest={backtest}
                  loading={btLoading}
                  error={btError}
                  onRunBacktest={() => void fetchBacktest(appliedWeights)}
                />
              )}
              {activeTab === "method" && (
                <MethodTab
                  data={portfolio}
                  status={status}
                  appliedWeightsPct={appliedWeights}
                  riskFreeRate={appliedRf}
                />
              )}
            </>
          )}
        </section>
      </main>
    </div>
  );
}
