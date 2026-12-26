"use client";

import { useCallback, useEffect, useState } from "react";
import { LayoutDashboard, TrendingUp, ShieldAlert, Zap, CheckCircle2, BookOpen, AlertTriangle, Info, GitCompare } from "lucide-react";
import type { BacktestPayload, DataStatus, PortfolioMode, PortfolioPayload, SymbolEntry, TabId } from "@/lib/types";
import { fmtInr } from "@/lib/format";
import { Sidebar } from "./Sidebar";
import { OverviewTab } from "./OverviewTab";
import { PerformanceTab } from "./PerformanceTab";
import { VarEsTab } from "./VarEsTab";
import { StressTab } from "./StressTab";
import { CompareTab } from "./CompareTab";
import { BacktestTab } from "./BacktestTab";
import { MethodTab } from "./MethodTab";

const TABS: { id: TabId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "performance", label: "Performance", icon: TrendingUp },
  { id: "var-es", label: "VaR & ES", icon: ShieldAlert },
  { id: "stress", label: "Stress Tests", icon: Zap },
  { id: "compare", label: "Compare A vs B", icon: GitCompare },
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

function sameMap(a: Record<string, number>, b: Record<string, number>, tol = 1e-3): boolean {
  const ak = Object.keys(a);
  const bk = Object.keys(b);
  if (ak.length !== bk.length) return false;
  return ak.every((k) => k in b && Number.isFinite(a[k]) && Math.abs(a[k] - b[k]) <= tol);
}

export function RiskLensApp() {
  const [status, setStatus] = useState<DataStatus | null>(null);
  const [mode, setMode] = useState<PortfolioMode>("percent");
  const [appliedMode, setAppliedMode] = useState<PortfolioMode>("percent");

  const [draftWeights, setDraftWeights] = useState<Record<string, number>>({});
  const [appliedWeights, setAppliedWeights] = useState<Record<string, number>>({});
  const [draftAmounts, setDraftAmounts] = useState<Record<string, number>>({});
  const [appliedAmounts, setAppliedAmounts] = useState<Record<string, number>>({});
  const [draftPortfolioValue, setDraftPortfolioValue] = useState(1_000_000);
  const [appliedPortfolioValue, setAppliedPortfolioValue] = useState(1_000_000);
  const [draftNames, setDraftNames] = useState<Record<string, string>>({});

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

  const buildRequestBody = useCallback(
    (
      reqMode: PortfolioMode,
      weightsPct: Record<string, number>,
      amountsInr: Record<string, number>,
      pvInr: number,
      rfDecimal: number,
      costBps = 0,
    ) => {
      if (reqMode === "amount") {
        return { mode: "amount" as const, amounts: amountsInr, riskFreeRate: rfDecimal, costBps };
      }
      return {
        mode: "percent" as const,
        weights: weightsPct,
        portfolioValueInr: pvInr,
        riskFreeRate: rfDecimal,
        costBps,
      };
    },
    [],
  );

  const fetchAnalysis = useCallback(
    async (
      reqMode: PortfolioMode,
      weightsPct: Record<string, number>,
      amountsInr: Record<string, number>,
      pvInr: number,
      rfDecimal: number,
      costBps = 0,
    ) => {
      const res = await fetch("/api/v1/portfolio/analyse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildRequestBody(reqMode, weightsPct, amountsInr, pvInr, rfDecimal, costBps)),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `API error ${res.status}` }));
        throw new Error(err.detail || "Failed to calculate portfolio.");
      }
      return (await res.json()) as PortfolioPayload;
    },
    [buildRequestBody],
  );

  const fetchBacktest = useCallback(
    async (reqMode: PortfolioMode, weightsPct: Record<string, number>, amountsInr: Record<string, number>, pvInr: number) => {
      setBtLoading(true);
      setBtError(null);
      try {
        const res = await fetch("/api/v1/portfolio/backtest", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(buildRequestBody(reqMode, weightsPct, amountsInr, pvInr, appliedRf, 0)),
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
    },
    [buildRequestBody, appliedRf],
  );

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
        const initAmounts: Record<string, number> = {};
        for (const [tk, pct] of Object.entries(st.defaultWeights)) {
          initAmounts[tk] = Math.round((pct / 100) * st.portfolioValueInr * 100) / 100;
        }
        setStatus(st);
        setDraftWeights(st.defaultWeights);
        setAppliedWeights(st.defaultWeights);
        setDraftAmounts(initAmounts);
        setAppliedAmounts(initAmounts);
        setDraftPortfolioValue(st.portfolioValueInr);
        setAppliedPortfolioValue(st.portfolioValueInr);
        setDraftNames(st.displayNames);
        setRiskFreePct(Number((st.defaultRiskFreeRate * 100).toFixed(2)));
        setAppliedRf(st.defaultRiskFreeRate);

        const analysed = await fetchAnalysis("percent", st.defaultWeights, initAmounts, st.portfolioValueInr, st.defaultRiskFreeRate, 0);
        setPortfolio(analysed);
        void fetchBacktest("percent", st.defaultWeights, initAmounts, st.portfolioValueInr);
      } catch (err) {
        setBootError(err instanceof Error ? err.message : "Failed to initialize RiskLens API.");
      } finally {
        setLoading(false);
      }
    }
    void boot();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const hasPendingChanges =
    portfolio !== null &&
    (mode !== appliedMode ||
      Math.abs(riskFreePct / 100 - appliedRf) > 1e-6 ||
      (mode === "percent"
        ? !sameMap(draftWeights, appliedWeights) || Math.abs(draftPortfolioValue - appliedPortfolioValue) > 0.01
        : !sameMap(draftAmounts, appliedAmounts, 0.01)));

  function handleChangeMode(next: PortfolioMode) {
    if (next === mode) return;
    setSidebarError(null);
    if (next === "amount") {
      // Percent -> Amount: preserve holdings and convert using active portfolio value (fallback ₹10,00,000).
      const base = Number.isFinite(draftPortfolioValue) && draftPortfolioValue > 0 ? draftPortfolioValue : appliedPortfolioValue;
      const converted: Record<string, number> = {};
      for (const [t, pct] of Object.entries(draftWeights)) {
        converted[t] = Number.isFinite(pct) && pct >= 0 ? Math.round((base * pct) / 100 * 100) / 100 : 0;
      }
      setDraftAmounts(converted);
    } else {
      // Amount -> Percent: preserve holdings and convert cleanly to exact 100.00% if total > 0.
      const tickers = Object.keys(draftAmounts);
      const total = tickers.reduce((acc, t) => acc + (Number.isFinite(draftAmounts[t]) && draftAmounts[t] > 0 ? draftAmounts[t] : 0), 0);
      const converted: Record<string, number> = {};
      if (total > 0) {
        let running = 0;
        let lastPos = tickers[tickers.length - 1];
        for (const t of tickers) {
          const val = Number.isFinite(draftAmounts[t]) && draftAmounts[t] > 0 ? draftAmounts[t] : 0;
          const pct = Math.round((val / total) * 10000) / 100;
          converted[t] = pct;
          running += pct;
          if (val > 0) lastPos = t;
        }
        converted[lastPos] = Math.round((converted[lastPos] + (100 - running)) * 100) / 100;
        setDraftPortfolioValue(Math.round(total * 100) / 100);
      } else {
        for (const t of tickers) converted[t] = 0;
      }
      setDraftWeights(converted);
    }
    setMode(next);
  }

  function handleChangeWeight(ticker: string, value: number) {
    setDraftWeights((prev) => ({ ...prev, [ticker]: value }));
    setSidebarError(null);
  }

  function handleChangeAmount(ticker: string, value: number) {
    setDraftAmounts((prev) => ({ ...prev, [ticker]: value }));
    setSidebarError(null);
  }

  function handleRemoveTicker(ticker: string) {
    setDraftWeights((prev) => {
      const next = { ...prev };
      delete next[ticker];
      return next;
    });
    setDraftAmounts((prev) => {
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
    setDraftAmounts((prev) => ({ ...prev, [tk]: 0 }));
    setSidebarError(null);
  }

  function handleEqualWeights() {
    if (mode === "amount") {
      const tickers = Object.keys(draftAmounts);
      const total = tickers.reduce((acc, t) => acc + (Number.isFinite(draftAmounts[t]) && draftAmounts[t] > 0 ? draftAmounts[t] : 0), 0);
      const base = total > 0 ? total : draftPortfolioValue > 0 ? draftPortfolioValue : 10_000;
      const share = Math.round((base / tickers.length) * 100) / 100;
      const next: Record<string, number> = {};
      tickers.forEach((t, i) => {
        next[t] = i === tickers.length - 1 ? Math.round((base - share * (tickers.length - 1)) * 100) / 100 : share;
      });
      setDraftAmounts(next);
    } else {
      setDraftWeights((prev) => equalPct(Object.keys(prev)));
    }
    setSidebarError(null);
  }

  function handleResetDefault() {
    if (!status) return;
    const initAmounts: Record<string, number> = {};
    for (const [tk, pct] of Object.entries(status.defaultWeights)) {
      initAmounts[tk] = Math.round((pct / 100) * status.portfolioValueInr * 100) / 100;
    }
    setDraftWeights({ ...status.defaultWeights });
    setDraftAmounts(initAmounts);
    setDraftPortfolioValue(status.portfolioValueInr);
    setDraftNames((prev) => ({ ...prev, ...status.displayNames }));
    setRiskFreePct(Number((status.defaultRiskFreeRate * 100).toFixed(2)));
    setSidebarError(null);
  }

  async function handleApply() {
    setSidebarError(null);
    setLoading(true);
    try {
      const rfDec = riskFreePct / 100;
      const analysed = await fetchAnalysis(mode, draftWeights, draftAmounts, draftPortfolioValue, rfDec, portfolio?.meta.costBps ?? 0);
      setPortfolio(analysed);
      setAppliedMode(mode);
      setAppliedWeights({ ...draftWeights });
      setAppliedAmounts({ ...draftAmounts });
      setAppliedPortfolioValue(analysed.meta.portfolioValueInr);
      setAppliedRf(rfDec);
      if (analysed.meta.isDefaultPortfolio && Math.abs(analysed.meta.portfolioValueInr - (status?.portfolioValueInr ?? 1_000_000)) < 0.01) {
        void fetchBacktest(mode, draftWeights, draftAmounts, analysed.meta.portfolioValueInr);
      } else {
        // Strict isolation: never show the 5-asset baseline for another portfolio or amount.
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
      const analysed = await fetchAnalysis(appliedMode, appliedWeights, appliedAmounts, appliedPortfolioValue, appliedRf, bps);
      setPortfolio(analysed);
    } catch (err) {
      setSidebarError(err instanceof Error ? err.message : "Failed to update transaction costs.");
    } finally {
      setCostLoading(false);
    }
  }

  const activeSummary = portfolio
    ? portfolio.holdings.length <= 6
      ? portfolio.holdings.map((h) => `${h.symbol} ${(h.weight * 100).toFixed(0)}%`).join(" · ")
      : `${portfolio.holdings.length} holdings · Top: ${[...portfolio.holdings]
          .sort((a, b) => b.weight - a.weight)
          .slice(0, 3)
          .map((h) => `${h.symbol} ${(h.weight * 100).toFixed(1)}%`)
          .join(", ")}`
    : "";

  return (
    <div className="flex flex-col lg:flex-row min-h-screen">
      <Sidebar
        status={status}
        mode={mode}
        draftWeights={draftWeights}
        draftAmounts={draftAmounts}
        draftPortfolioValue={draftPortfolioValue}
        draftNames={draftNames}
        hasPendingChanges={hasPendingChanges}
        riskFreePct={riskFreePct}
        loading={loading}
        error={sidebarError}
        onChangeMode={handleChangeMode}
        onChangeWeight={handleChangeWeight}
        onChangeAmount={handleChangeAmount}
        onChangePortfolioValue={(val) => {
          setDraftPortfolioValue(val);
          setSidebarError(null);
        }}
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
        <header className="bg-white border-b border-[var(--border)] px-6 py-4 sticky top-0 z-20">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-lg font-bold text-[#10203c] tracking-tight">
                {portfolio?.meta.isDefaultPortfolio === false
                  ? portfolio.holdings.length === 1
                    ? `Single-Asset Risk Analysis — ${portfolio.holdings[0].symbol}`
                    : `Custom Portfolio Risk Analysis (${portfolio.holdings.length} holdings)`
                  : "Original 5-Asset Demonstration Portfolio"}
              </h1>
              <p className="text-xs text-[var(--muted)] mt-0.5">
                {portfolio
                  ? `${activeSummary} · Total ${fmtInr(portfolio.meta.portfolioValueInr)} · ${portfolio.meta.firstDate} to ${portfolio.meta.dataThrough}`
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
            <div className="mt-2.5 rounded-md bg-amber-50 border border-amber-200 px-3 py-1.5 text-xs text-amber-900">
              <strong>Results below reflect the last applied portfolio:</strong> {activeSummary} ({fmtInr(portfolio.meta.portfolioValueInr)}). Pending edits have not been applied.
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
                    active ? "bg-[#10203c] text-white" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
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

          {portfolio && portfolio.meta.warnings.length > 0 && (() => {
            const infoItems = portfolio.meta.warnings.filter((w) => w.includes("independently verified"));
            const warnItems = portfolio.meta.warnings.filter((w) => !w.includes("independently verified"));
            return (
              <div className="mb-4 space-y-2">
                {infoItems.length > 0 && (
                  <div className="rounded-lg bg-blue-50 border border-blue-200 px-4 py-2.5 text-xs text-slate-800 flex items-start gap-2.5">
                    <Info className="w-4 h-4 shrink-0 mt-0.5 text-[#1b64be]" />
                    <div className="space-y-1">
                      {infoItems.map((w) => (
                        <div key={w}>{w}</div>
                      ))}
                    </div>
                  </div>
                )}
                {warnItems.length > 0 && (
                  <div className="rounded-lg bg-amber-50 border border-amber-200 px-4 py-2.5 text-xs text-amber-900 flex items-start gap-2.5">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
                    <div className="space-y-1">
                      {warnItems.map((w) => (
                        <div key={w}>{w}</div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })()}

          {!portfolio && !bootError && (
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 animate-pulse">
              {[...Array(8)].map((_, i) => (
                <div key={i} className="card h-[124px] bg-slate-100/80" />
              ))}
            </div>
          )}

          {portfolio && (
            <>
              {activeTab === "overview" && (
                <OverviewTab
                  data={portfolio}
                  mode={mode}
                  draftWeights={draftWeights}
                  draftAmounts={draftAmounts}
                  onChangeWeight={handleChangeWeight}
                  onChangeAmount={handleChangeAmount}
                  onRemoveTicker={handleRemoveTicker}
                />
              )}
              {activeTab === "performance" && (
                <PerformanceTab data={portfolio} onRefetchWithCost={handleRefetchCost} costLoading={costLoading} />
              )}
              {activeTab === "var-es" && <VarEsTab data={portfolio} />}
              {activeTab === "stress" && (
                <StressTab
                  data={portfolio}
                  appliedMode={appliedMode}
                  appliedWeightsPct={appliedWeights}
                  appliedAmountsInr={appliedAmounts}
                  appliedPortfolioValue={appliedPortfolioValue}
                  appliedRf={appliedRf}
                />
              )}
              {activeTab === "compare" && (
                <CompareTab
                  data={portfolio}
                  status={status}
                  appliedMode={appliedMode}
                  appliedWeightsPct={appliedWeights}
                  appliedAmountsInr={appliedAmounts}
                  appliedPortfolioValue={appliedPortfolioValue}
                  appliedRf={appliedRf}
                />
              )}
              {activeTab === "backtest" && (
                <BacktestTab
                  data={portfolio}
                  backtest={backtest}
                  loading={btLoading}
                  error={btError}
                  onRunBacktest={() => void fetchBacktest(appliedMode, appliedWeights, appliedAmounts, appliedPortfolioValue)}
                />
              )}
              {activeTab === "method" && (
                <MethodTab
                  data={portfolio}
                  status={status}
                  appliedMode={appliedMode}
                  appliedWeightsPct={appliedWeights}
                  appliedAmountsInr={appliedAmounts}
                  appliedPortfolioValue={appliedPortfolioValue}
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
