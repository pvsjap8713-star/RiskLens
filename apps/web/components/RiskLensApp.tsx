"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Compass,
  GitCompare,
  Info,
  LayoutDashboard,
  ShieldAlert,
  SlidersHorizontal,
  TrendingUp,
} from "lucide-react";
import type { BacktestPayload, DataStatus, PortfolioMode, PortfolioPayload, SymbolEntry, TabId } from "@/lib/types";
import { fmtDate, fmtInr } from "@/lib/format";
import { Sidebar } from "./Sidebar";
import { OverviewTab } from "./OverviewTab";
import { PerformanceTab } from "./PerformanceTab";
import { VarEsTab } from "./VarEsTab";
import { FrontierTab } from "./FrontierTab";
import { StressTab } from "./StressTab";
import { CompareTab } from "./CompareTab";
import { BacktestTab } from "./BacktestTab";
import { MethodTab } from "./MethodTab";
import { ToastStack, type ToastMessage } from "./ui/Toast";

const TABS: { id: TabId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "performance", label: "Performance", icon: TrendingUp },
  { id: "var-es", label: "VaR & ES", icon: ShieldAlert },
  { id: "frontier", label: "Frontier", icon: Compass },
  { id: "stress", label: "Stress Tests", icon: Activity },
  { id: "compare", label: "Compare", icon: GitCompare },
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
  const [mobileBuilderOpen, setMobileBuilderOpen] = useState(false);

  const [loading, setLoading] = useState(true);
  const [costLoading, setCostLoading] = useState(false);
  const [btLoading, setBtLoading] = useState(false);
  const [sidebarError, setSidebarError] = useState<string | null>(null);
  const [btError, setBtError] = useState<string | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const toastSeq = useRef(0);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const pushToast = useCallback((kind: ToastMessage["kind"], text: string) => {
    const id = ++toastSeq.current;
    setToasts((prev) => [...prev.slice(-2), { id, kind, text }]);
  }, []);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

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
      const base = Number.isFinite(draftPortfolioValue) && draftPortfolioValue > 0 ? draftPortfolioValue : appliedPortfolioValue;
      const converted: Record<string, number> = {};
      for (const [t, pct] of Object.entries(draftWeights)) {
        converted[t] = Number.isFinite(pct) && pct >= 0 ? Math.round(((base * pct) / 100) * 100) / 100 : 0;
      }
      setDraftAmounts(converted);
    } else {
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
    pushToast("info", `Added ${entry.symbol} to draft. Assign a weight or amount to apply.`);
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
    pushToast("info", "Restored Original 5-asset portfolio in draft.");
  }

  function handleLoadDraftWeights(weightsPct: Record<string, number>, label: string) {
    setMode("percent");
    setDraftWeights({ ...weightsPct });
    const nextAmounts: Record<string, number> = {};
    for (const [t, pct] of Object.entries(weightsPct)) {
      nextAmounts[t] = Math.round(((appliedPortfolioValue * pct) / 100) * 100) / 100;
    }
    setDraftAmounts(nextAmounts);
    setSidebarError(null);
    pushToast("info", `Loaded ${label} weights into draft. Click Apply Portfolio to run full risk analysis.`);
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
        setBacktest(null);
        setBtError(null);
      }
      pushToast(
        "success",
        `Analysed ${analysed.holdings.length} holding${analysed.holdings.length === 1 ? "" : "s"} (${fmtInr(analysed.meta.portfolioValueInr)}).`,
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Invalid portfolio.";
      setSidebarError(msg);
      pushToast("error", "Portfolio update blocked. Previous valid portfolio remains active.");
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
      pushToast("success", `Rebalancing costs updated to ${bps} bps.`);
    } catch (err) {
      setSidebarError(err instanceof Error ? err.message : "Failed to update transaction costs.");
    } finally {
      setCostLoading(false);
    }
  }

  function handleTabKeyDown(e: React.KeyboardEvent, idx: number) {
    let next = idx;
    if (e.key === "ArrowRight") next = (idx + 1) % TABS.length;
    else if (e.key === "ArrowLeft") next = (idx - 1 + TABS.length) % TABS.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = TABS.length - 1;
    else return;
    e.preventDefault();
    setActiveTab(TABS[next].id);
    tabRefs.current[next]?.focus();
  }

  const activeTitle = portfolio
    ? portfolio.meta.isDefaultPortfolio
      ? "Original 5-Asset Demonstration Portfolio"
      : portfolio.holdings.length === 1
      ? `Single-Asset Analysis — ${portfolio.holdings[0].name}`
      : `Custom Portfolio (${portfolio.holdings.length} holdings)`
    : "Loading portfolio snapshot…";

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
    <div className="flex flex-col lg:flex-row min-h-screen bg-[var(--bg)]">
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
        mobileOpen={mobileBuilderOpen}
        onCloseMobile={() => setMobileBuilderOpen(false)}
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
        {/* Compact mobile / tablet brand + edit button */}
        <div className="lg:hidden bg-[#1e2421] text-white px-4 py-2.5 flex items-center justify-between border-b border-[#2c3530]">
          <div className="flex items-center gap-2 min-w-0">
            <div className="h-6 w-6 rounded-[4px] bg-[#1b6b52] flex items-center justify-center font-semibold text-[11px] shrink-0">
              RL
            </div>
            <span className="text-sm font-semibold tracking-tight truncate">RiskLens</span>
            <span className="hidden sm:inline text-[11px] text-[#aab6af] truncate">· Research Desk</span>
          </div>
          <button
            type="button"
            onClick={() => setMobileBuilderOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-[5px] bg-white/10 hover:bg-white/18 border border-white/15 px-3 py-1.5 text-xs font-medium cursor-pointer shrink-0"
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            Edit Portfolio
            {hasPendingChanges && <span className="h-1.5 w-1.5 rounded-full bg-[#dca241]" />}
          </button>
        </div>

        {/* Clean editorial top header + bottom-border navigation */}
        <header className="bg-white border-b border-[var(--border)] px-4 sm:px-6 lg:px-8 pt-4 sticky top-0 z-20">
          <div className="max-w-[1380px] mx-auto">
            <div className="flex flex-wrap items-start justify-between gap-3 pb-2.5">
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h1 className="text-[17px] sm:text-[18px] font-semibold text-[var(--navy)] tracking-tight leading-tight">
                    {activeTitle}
                  </h1>
                  {portfolio && (
                    <span className="tag bg-[var(--surface-tint)] text-[var(--text-secondary)] border border-[var(--border)]">
                      {portfolio.holdings.length} holding{portfolio.holdings.length === 1 ? "" : "s"}
                    </span>
                  )}
                  {hasPendingChanges && (
                    <span className="tag bg-[var(--warn-soft)] text-[var(--warn)] border border-[#e6cfa0]">
                      Draft changes pending
                    </span>
                  )}
                </div>
                <p className="text-[12px] text-[var(--muted)] mt-0.5 truncate">
                  {portfolio
                    ? `${activeSummary} · ${fmtDate(portfolio.meta.firstDate)} – ${fmtDate(portfolio.meta.dataThrough)}`
                    : "Retrieving verified NSE historical dataset…"}
                </p>
              </div>
              <div className="hidden md:flex items-center gap-2 text-[11px] shrink-0 pt-0.5">
                <span className="tag bg-[var(--accent-soft)] text-[var(--accent)] border border-[#c1ddd2]">
                  {status?.provider ?? "Yahoo Finance"} · NSE-verified
                </span>
                <span className="tag bg-[var(--surface-subtle)] text-[var(--muted)] border border-[var(--border)]">
                  Historical snapshot · Not advice
                </span>
              </div>
            </div>

            {hasPendingChanges && portfolio && (
              <div className="mb-2.5 rounded-[5px] bg-[var(--warn-soft)] border border-[#e6cfa0] px-3 py-1.5 text-[11.5px] text-[#7c5112] flex flex-wrap items-center justify-between gap-2">
                <span>
                  Displaying last applied portfolio: <strong>{fmtInr(portfolio.meta.portfolioValueInr)}</strong> ({portfolio.holdings.length} holdings). Draft edits are not applied yet.
                </span>
                <button
                  type="button"
                  onClick={() => setMobileBuilderOpen(true)}
                  className="lg:hidden font-semibold underline cursor-pointer"
                >
                  Review draft
                </button>
              </div>
            )}

            {/* Institutional underline tab bar */}
            <nav
              role="tablist"
              aria-label="RiskLens analytical sections"
              className="flex gap-1 overflow-x-auto no-scrollbar -mb-px"
            >
              {TABS.map((tab, idx) => {
                const Icon = tab.icon;
                const active = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    ref={(el) => {
                      tabRefs.current[idx] = el;
                    }}
                    id={`tab-${tab.id}`}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    aria-controls={`panel-${tab.id}`}
                    tabIndex={active ? 0 : -1}
                    onClick={() => setActiveTab(tab.id)}
                    onKeyDown={(e) => handleTabKeyDown(e, idx)}
                    className={`relative inline-flex items-center gap-1.5 px-2.5 py-2.5 text-[12px] whitespace-nowrap transition cursor-pointer border-b-2 ${
                      active
                        ? "border-[var(--navy)] text-[var(--navy)] font-semibold"
                        : "border-transparent text-[var(--muted)] font-medium hover:text-[var(--text)] hover:border-[var(--border-strong)]"
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5 shrink-0" />
                    {tab.label}
                  </button>
                );
              })}
            </nav>
          </div>
        </header>

        {/* Main analytical workspace */}
        <section
          id={`panel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`tab-${activeTab}`}
          className="px-4 sm:px-6 lg:px-8 py-6 max-w-[1380px] w-full mx-auto flex-1"
        >
          {bootError && (
            <div className="card p-5 border-[#e8c4c6] bg-[var(--bad-soft)] text-[var(--bad)] text-sm">
              <strong>Could not connect to RiskLens API:</strong> {bootError}
            </div>
          )}

          {loading && portfolio && (
            <div className="mb-4 flex items-center gap-2 rounded-[6px] border border-[#c1ddd2] bg-[var(--accent-soft)] px-3.5 py-2 text-xs text-[var(--accent)]">
              <span className="h-2 w-2 rounded-full bg-[var(--accent)] animate-pulse" />
              Recalculating risk metrics on verified historical prices…
            </div>
          )}

          {portfolio && portfolio.meta.warnings.length > 0 && (() => {
            const infoItems = portfolio.meta.warnings.filter((w) => w.includes("independently verified"));
            const warnItems = portfolio.meta.warnings.filter((w) => !w.includes("independently verified"));
            return (
              <div className="mb-5 space-y-2">
                {infoItems.length > 0 && (
                  <div className="rounded-[6px] bg-[var(--accent-soft)] border border-[#c1ddd2] px-4 py-2.5 text-xs text-[var(--text)] flex items-start gap-2.5">
                    <Info className="w-4 h-4 shrink-0 mt-0.5 text-[var(--accent)]" />
                    <div className="space-y-1">
                      {infoItems.map((w) => (
                        <div key={w}>{w}</div>
                      ))}
                    </div>
                  </div>
                )}
                {warnItems.length > 0 && (
                  <div className="rounded-[6px] bg-[var(--warn-soft)] border border-[#e6cfa0] px-4 py-2.5 text-xs text-[#7c5112] flex items-start gap-2.5">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[var(--warn)]" />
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
            <div className="space-y-5">
              <div className="skeleton h-[96px] w-full" />
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
                <div className="skeleton h-[340px] lg:col-span-8" />
                <div className="skeleton h-[340px] lg:col-span-4" />
              </div>
              <div className="skeleton h-[220px] w-full" />
            </div>
          )}

          {portfolio && (
            <div key={activeTab} className="panel-enter">
              {activeTab === "overview" && (
                <OverviewTab
                  data={portfolio}
                  mode={mode}
                  draftWeights={draftWeights}
                  draftAmounts={draftAmounts}
                  onChangeWeight={handleChangeWeight}
                  onChangeAmount={handleChangeAmount}
                  onRemoveTicker={handleRemoveTicker}
                  onOpenTab={setActiveTab}
                />
              )}
              {activeTab === "performance" && (
                <PerformanceTab data={portfolio} onRefetchWithCost={handleRefetchCost} costLoading={costLoading} />
              )}
              {activeTab === "var-es" && <VarEsTab data={portfolio} />}
              {activeTab === "frontier" && (
                <FrontierTab
                  data={portfolio}
                  appliedMode={appliedMode}
                  appliedWeightsPct={appliedWeights}
                  appliedAmountsInr={appliedAmounts}
                  appliedPortfolioValue={appliedPortfolioValue}
                  appliedRf={appliedRf}
                  onLoadDraftWeights={handleLoadDraftWeights}
                  onNotify={pushToast}
                />
              )}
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
                  onNotify={pushToast}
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
                  onNotify={pushToast}
                />
              )}
            </div>
          )}
        </section>

        <footer className="border-t border-[var(--border)] bg-white px-4 sm:px-6 lg:px-8 py-3 text-[11px] text-[var(--muted)]">
          <div className="max-w-[1380px] mx-auto flex flex-wrap items-center justify-between gap-2">
            <span>
              RiskLens — Portfolio Risk Research Desk · Snapshot{" "}
              <span className="num text-[var(--text-secondary)]">{status?.versionId ?? "—"}</span>
            </span>
            <span>Historical market data · Educational use only · Not investment advice</span>
          </div>
        </footer>
      </main>

      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}
