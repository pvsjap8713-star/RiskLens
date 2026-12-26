"use client";

import { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Maximize2,
  Play,
  Plus,
  RotateCcw,
  Scale,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import type { DataStatus, PortfolioMode, SymbolEntry } from "@/lib/types";
import { fmtInr } from "@/lib/format";

interface SidebarProps {
  status: DataStatus | null;
  mode: PortfolioMode;
  draftWeights: Record<string, number>;
  draftAmounts: Record<string, number>;
  draftPortfolioValue: number;
  draftNames: Record<string, string>;
  hasPendingChanges: boolean;
  riskFreePct: number;
  loading: boolean;
  error: string | null;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onChangeMode: (next: PortfolioMode) => void;
  onChangeWeight: (ticker: string, value: number) => void;
  onChangeAmount: (ticker: string, value: number) => void;
  onChangePortfolioValue: (val: number) => void;
  onRemoveTicker: (ticker: string) => void;
  onAddSymbol: (entry: SymbolEntry) => void;
  onEqualWeights: () => void;
  onResetDefault: () => void;
  onChangeRf: (pct: number) => void;
  onApply: () => void;
}

export function validatePortfolioDraft(
  mode: PortfolioMode,
  weights: Record<string, number>,
  amounts: Record<string, number>,
  portfolioValue: number,
  names: Record<string, string>,
  minAssets: number,
  maxAssets: number,
): string | null {
  const tickers = Object.keys(mode === "amount" ? amounts : weights);
  if (tickers.length < minAssets) return `Select at least ${minAssets} asset${minAssets === 1 ? "" : "s"}.`;
  if (tickers.length > maxAssets) {
    return `Portfolio exceeds the current server capacity (${maxAssets} holdings). Remove ${tickers.length - maxAssets}.`;
  }

  if (mode === "amount") {
    for (const ticker of tickers) {
      const val = amounts[ticker];
      const label = names[ticker] ?? ticker.replace(".NS", "");
      if (!Number.isFinite(val)) return `Enter a valid rupee amount for ${label}. Use 0 to exclude it.`;
      if (val < 0) return `Amount for ${label} cannot be negative.`;
    }
    const total = tickers.reduce((acc, t) => acc + amounts[t], 0);
    if (!Number.isFinite(total) || total <= 0) {
      return "Total investment must be greater than ₹0.";
    }
    return null;
  }

  if (!Number.isFinite(portfolioValue) || portfolioValue <= 0) {
    return "Portfolio value must be greater than ₹0.";
  }
  for (const ticker of tickers) {
    const val = weights[ticker];
    const label = names[ticker] ?? ticker.replace(".NS", "");
    if (!Number.isFinite(val)) return `Enter a valid percentage for ${label}. Use 0 to exclude it.`;
    if (val < 0 || val > 100) return `${label} must be between 0% and 100%.`;
  }
  const total = tickers.reduce((acc, t) => acc + weights[t], 0);
  if (Math.abs(total - 100) > 0.005) {
    const diff = Math.abs(total - 100);
    const action = total < 100 ? "Add" : "Remove";
    return `Total is ${total.toFixed(2)}%, not 100%. ${action} ${diff.toFixed(2)} percentage points.`;
  }
  return null;
}

export function Sidebar({
  status,
  mode,
  draftWeights,
  draftAmounts,
  draftPortfolioValue,
  draftNames,
  hasPendingChanges,
  riskFreePct,
  loading,
  error,
  mobileOpen,
  onCloseMobile,
  onChangeMode,
  onChangeWeight,
  onChangeAmount,
  onChangePortfolioValue,
  onRemoveTicker,
  onAddSymbol,
  onEqualWeights,
  onResetDefault,
  onChangeRf,
  onApply,
}: SidebarProps) {
  const [query, setQuery] = useState("");
  const [holdingsFilter, setHoldingsFilter] = useState("");
  const [matches, setMatches] = useState<SymbolEntry[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [workspaceOpen, setWorkspaceOpen] = useState(false);
  const searchRef = useRef<HTMLDivElement>(null);

  const tickers = Object.keys(mode === "amount" ? draftAmounts : draftWeights);
  const minAssets = status?.minAssets ?? 1;
  const maxAssets = status?.maxAssets ?? 150;
  const totalPct = tickers.reduce((acc, t) => acc + (Number.isFinite(draftWeights[t]) ? draftWeights[t] : 0), 0);
  const totalInr = tickers.reduce((acc, t) => acc + (Number.isFinite(draftAmounts[t]) ? draftAmounts[t] : 0), 0);

  const draftValidationError = validatePortfolioDraft(
    mode,
    draftWeights,
    draftAmounts,
    draftPortfolioValue,
    draftNames,
    minAssets,
    maxAssets,
  );
  const isValid = draftValidationError === null;
  const canApply = !loading && isValid;

  const filteredTickers = tickers.filter((t) => {
    if (!holdingsFilter.trim()) return true;
    const q = holdingsFilter.toLowerCase();
    return t.toLowerCase().includes(q) || (draftNames[t] ?? "").toLowerCase().includes(q);
  });

  useEffect(() => {
    if (!searchOpen) return;
    const handle = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await fetch(`/api/v1/symbols?q=${encodeURIComponent(query)}&limit=15`);
        if (res.ok) {
          const data = await res.json();
          setMatches(data.symbols ?? []);
        }
      } catch {
        setMatches([]);
      } finally {
        setSearching(false);
      }
    }, 180);
    return () => clearTimeout(handle);
  }, [query, searchOpen]);

  useEffect(() => {
    if (!searchOpen) return;
    function handleOutside(e: MouseEvent) {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) setSearchOpen(false);
    }
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") setSearchOpen(false);
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, [searchOpen]);

  useEffect(() => {
    if (!workspaceOpen && !mobileOpen) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setWorkspaceOpen(false);
        onCloseMobile();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [workspaceOpen, mobileOpen, onCloseMobile]);

  const pctDiff = 100 - totalPct;

  const builderContent = (
    <div className="flex flex-col h-full">
      {/* Brand header */}
      <div className="px-5 pt-5 pb-4 border-b border-white/[0.08] flex items-start justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="h-7 w-7 rounded-[5px] bg-[#2468b8] flex items-center justify-center font-semibold text-[12px] tracking-tight text-white shrink-0">
            RL
          </div>
          <div className="min-w-0">
            <div className="text-[15.5px] font-semibold leading-tight tracking-tight text-white">RiskLens</div>
            <div className="text-[11px] text-[#9fb0c8] leading-tight mt-0.5 truncate">Portfolio Risk Research Desk</div>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close portfolio builder"
          className="lg:hidden rounded p-1 text-slate-300 hover:bg-white/10 hover:text-white cursor-pointer"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* Snapshot stamp */}
      {status && (
        <div className="px-5 py-2 border-b border-white/[0.06] flex items-center justify-between text-[11px]">
          <span className="text-[#8fa3bf]">Verified snapshot</span>
          <span className="num text-[#dbe5f2] font-medium">{status.dataThrough}</span>
        </div>
      )}

      {/* Main builder body */}
      <div className="p-4 flex-1 flex flex-col gap-4 overflow-y-auto sidebar-scroll">
        {/* Mode Switcher */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <span className="text-[11px] font-medium text-[#a9bbd3]">Allocation input</span>
            <span className="text-[10.5px] text-[#7f94b0] num">{tickers.length} selected</span>
          </div>
          <div
            role="radiogroup"
            aria-label="Portfolio input mode"
            className="grid grid-cols-2 rounded-[5px] bg-white/[0.06] p-0.5 border border-white/[0.1]"
          >
            <button
              type="button"
              role="radio"
              aria-checked={mode === "percent"}
              onClick={() => onChangeMode("percent")}
              className={`rounded-[4px] py-1.5 text-[11.5px] font-medium transition cursor-pointer ${
                mode === "percent"
                  ? "bg-[#2468b8] text-white"
                  : "text-[#b6c5d9] hover:text-white"
              }`}
            >
              % Weight
            </button>
            <button
              type="button"
              role="radio"
              aria-checked={mode === "amount"}
              onClick={() => onChangeMode("amount")}
              className={`rounded-[4px] py-1.5 text-[11.5px] font-medium transition cursor-pointer ${
                mode === "amount"
                  ? "bg-[#2468b8] text-white"
                  : "text-[#b6c5d9] hover:text-white"
              }`}
            >
              ₹ Amount
            </button>
          </div>
        </div>

        {/* Search & Add NSE symbol */}
        <div ref={searchRef}>
          <label htmlFor="rl-symbol-search" className="block text-[11px] font-medium text-[#a9bbd3] mb-1.5">
            Add NSE stock or ETF
          </label>
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-[#7f94b0] absolute left-2.5 top-2.5 pointer-events-none" />
            <input
              id="rl-symbol-search"
              type="text"
              autoComplete="off"
              value={query}
              onFocus={() => setSearchOpen(true)}
              onChange={(e) => {
                setQuery(e.target.value);
                setSearchOpen(true);
              }}
              placeholder="Search ticker or company..."
              className="w-full rounded-[5px] bg-white/[0.07] border border-white/[0.12] pl-8 pr-3 py-1.5 text-xs text-white placeholder:text-[#7f94b0] focus:outline-none focus:border-[#4b8ee0] focus:bg-white/[0.1] transition"
            />
            {searchOpen && (
              <div className="absolute z-40 left-0 right-0 mt-1 rounded-[6px] bg-white text-[var(--text)] shadow-lg border border-[var(--border-strong)] max-h-60 overflow-y-auto">
                <div className="flex items-center justify-between px-3 py-1.5 border-b border-[#edf1f5] text-[10.5px] text-[var(--muted)] bg-[var(--surface-subtle)] sticky top-0">
                  <span>{searching ? "Searching NSE symbols..." : `${matches.length} ${matches.length === 1 ? "match" : "matches"}`}</span>
                  <button
                    type="button"
                    onClick={() => setSearchOpen(false)}
                    className="hover:text-[var(--text)] font-medium cursor-pointer"
                  >
                    Close
                  </button>
                </div>
                {matches.map((entry) => {
                  const tk = `${entry.symbol}.NS`;
                  const exists = mode === "amount" ? tk in draftAmounts : tk in draftWeights;
                  const disabled = exists || tickers.length >= maxAssets;
                  return (
                    <button
                      key={entry.symbol}
                      type="button"
                      disabled={disabled}
                      onClick={() => {
                        onAddSymbol(entry);
                        setQuery("");
                        setSearchOpen(false);
                      }}
                      className="w-full text-left px-3 py-2 hover:bg-[var(--accent-soft)] disabled:opacity-45 disabled:hover:bg-white border-b border-[#f1f4f8] last:border-none flex items-center justify-between gap-2 transition cursor-pointer"
                    >
                      <div className="min-w-0">
                        <div className="num text-[11.5px] font-semibold text-[var(--navy)] truncate">{entry.symbol}</div>
                        <div className="text-[11px] text-[var(--muted)] truncate">{entry.name}</div>
                      </div>
                      <span className="tag bg-[var(--surface-tint)] text-[var(--text-secondary)] border border-[var(--border)] shrink-0">
                        {exists ? "Added" : (
                          <>
                            <Plus className="w-2.5 h-2.5" />
                            {entry.type}
                          </>
                        )}
                      </span>
                    </button>
                  );
                })}
                {!searching && matches.length === 0 && (
                  <div className="px-3 py-3 text-xs text-[var(--muted)]">No matching NSE symbol found.</div>
                )}
              </div>
            )}
          </div>
          {tickers.length > 25 && (
            <p className="text-[10.5px] text-amber-200/90 mt-1.5 leading-snug">
              Large portfolio ({tickers.length} holdings): uncached securities validate sequentially.
            </p>
          )}
        </div>

        {/* Table-like Holdings list */}
        <div className="flex flex-col">
          <div className="flex items-center justify-between pb-1.5 border-b border-white/[0.12]">
            <span className="text-[11px] font-medium text-[#a9bbd3]">
              {mode === "amount" ? "Security / Amount (₹)" : "Security / Weight (%)"}
            </span>
            <button
              type="button"
              onClick={() => setWorkspaceOpen(true)}
              className="inline-flex items-center gap-1 text-[10.5px] text-[#9ec4f0] hover:text-white transition cursor-pointer"
              title="Open expanded holdings editor"
            >
              <Maximize2 className="w-3 h-3" />
              Expand
            </button>
          </div>

          {tickers.length > 7 && (
            <input
              type="text"
              value={holdingsFilter}
              onChange={(e) => setHoldingsFilter(e.target.value)}
              placeholder="Filter holdings..."
              className="w-full mt-2 rounded-[4px] bg-white/[0.06] border border-white/[0.1] px-2.5 py-1 text-[11px] text-white placeholder:text-[#7f94b0] focus:outline-none focus:border-[#4b8ee0]"
            />
          )}

          <div className="divide-y divide-white/[0.06] max-h-[268px] overflow-y-auto sidebar-scroll pr-0.5 mt-0.5">
            {filteredTickers.map((ticker) => {
              const symbol = ticker.replace(".NS", "");
              const label = draftNames[ticker] ?? symbol;
              const amtVal = draftAmounts[ticker];
              const wtVal = draftWeights[ticker];
              const calcPct = totalInr > 0 && Number.isFinite(amtVal) && amtVal >= 0 ? (amtVal / totalInr) * 100 : 0;
              return (
                <div
                  key={ticker}
                  className="group flex items-center gap-2 py-2 hover:bg-white/[0.03] transition"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="num text-[11.5px] font-medium text-white shrink-0">{symbol}</span>
                      {mode === "amount" && Number.isFinite(calcPct) && (
                        <span className="num text-[10px] text-[#8fa3bf] shrink-0">{calcPct.toFixed(1)}%</span>
                      )}
                    </div>
                    <div className="text-[10.5px] text-[#8fa3bf] truncate">{label}</div>
                  </div>
                  <div className="relative flex items-center shrink-0">
                    {mode === "amount" && (
                      <span className="absolute left-2 text-[10.5px] text-[#8fa3bf] pointer-events-none">₹</span>
                    )}
                    <input
                      type="number"
                      min={0}
                      max={mode === "percent" ? 100 : undefined}
                      step={mode === "amount" ? 500 : 0.5}
                      aria-label={mode === "amount" ? `${label} amount in rupees` : `${label} allocation percentage`}
                      value={
                        mode === "amount"
                          ? Number.isFinite(amtVal) ? amtVal : ""
                          : Number.isFinite(wtVal) ? wtVal : ""
                      }
                      onChange={(e) => {
                        const next = e.target.value === "" ? NaN : Number(e.target.value);
                        if (mode === "amount") onChangeAmount(ticker, next);
                        else onChangeWeight(ticker, next);
                      }}
                      className={`num rounded-[4px] bg-white/[0.08] border border-white/[0.12] py-1 text-right text-[11.5px] text-white focus:outline-none focus:border-[#4b8ee0] focus:bg-white/[0.12] transition ${
                        mode === "amount" ? "w-[86px] pl-4.5 pr-2" : "w-[64px] pl-2 pr-5"
                      }`}
                    />
                    {mode === "percent" && (
                      <span className="absolute right-2 text-[10.5px] text-[#8fa3bf] pointer-events-none">%</span>
                    )}
                  </div>
                  <button
                    type="button"
                    disabled={tickers.length <= minAssets}
                    onClick={() => onRemoveTicker(ticker)}
                    aria-label={`Remove ${label}`}
                    title={`Remove ${label}`}
                    className="text-[#7287a3] hover:text-white disabled:opacity-20 p-0.5 rounded transition cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            })}
            {filteredTickers.length === 0 && (
              <div className="text-[11px] text-[#8fa3bf] py-3">
                {holdingsFilter.trim() ? "No holdings match filter." : "No securities added yet."}
              </div>
            )}
          </div>

          {/* Allocation total summary bar */}
          <div className="mt-1 pt-2 border-t border-white/[0.14] flex items-center justify-between text-[11.5px]">
            <span className="text-[#a9bbd3] font-medium">
              {mode === "amount" ? "Total invested" : "Total weight"}
            </span>
            <span className={`num font-semibold flex items-center gap-1.5 ${isValid ? "text-[#74d4b9]" : "text-[#f2c57c]"}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${isValid ? "bg-[#34b493]" : "bg-[#e3a749]"}`} />
              {mode === "amount"
                ? Number.isFinite(totalInr) && totalInr >= 0
                  ? fmtInr(totalInr)
                  : "Invalid"
                : `${totalPct.toFixed(2)}%`}
            </span>
          </div>
          {mode === "percent" && Math.abs(pctDiff) > 0.005 && Number.isFinite(totalPct) && (
            <div className="text-right text-[10.5px] text-[#f2c57c] num mt-0.5">
              {pctDiff > 0 ? `+${pctDiff.toFixed(2)} pp needed` : `${Math.abs(pctDiff).toFixed(2)} pp over`}
            </div>
          )}
        </div>

        {/* Quick utilities */}
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={onEqualWeights}
            className="flex items-center justify-center gap-1.5 rounded-[5px] bg-white/[0.06] hover:bg-white/[0.12] border border-white/[0.1] px-2.5 py-1.5 text-[11px] font-medium text-[#dbe5f2] transition cursor-pointer"
          >
            <Scale className="w-3.5 h-3.5" />
            Equal split
          </button>
          <button
            type="button"
            onClick={onResetDefault}
            className="flex items-center justify-center gap-1.5 rounded-[5px] bg-white/[0.06] hover:bg-white/[0.12] border border-white/[0.1] px-2.5 py-1.5 text-[11px] font-medium text-[#dbe5f2] transition cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Original 5
          </button>
        </div>

        {/* Collapsible Advanced Settings */}
        <div className="border-t border-white/[0.08] pt-3">
          <button
            type="button"
            aria-expanded={advancedOpen}
            onClick={() => setAdvancedOpen((prev) => !prev)}
            className="w-full flex items-center justify-between text-[11px] font-medium text-[#a9bbd3] hover:text-white transition cursor-pointer"
          >
            <span className="inline-flex items-center gap-1.5">
              <SlidersHorizontal className="w-3.5 h-3.5" />
              Assumptions &amp; value
            </span>
            {advancedOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>
          {advancedOpen && (
            <div className="mt-3 space-y-3 panel-enter">
              {mode === "percent" && (
                <div>
                  <label htmlFor="rl-pv-input" className="flex items-center justify-between text-[11px] text-[#a9bbd3] mb-1">
                    <span>Portfolio value (₹)</span>
                    <span className="num text-[10.5px] text-[#8fa3bf]">
                      {Number.isFinite(draftPortfolioValue) && draftPortfolioValue > 0 ? fmtInr(draftPortfolioValue) : "—"}
                    </span>
                  </label>
                  <input
                    id="rl-pv-input"
                    type="number"
                    min={1}
                    step={1000}
                    value={Number.isFinite(draftPortfolioValue) ? draftPortfolioValue : ""}
                    onChange={(e) => onChangePortfolioValue(e.target.value === "" ? NaN : Number(e.target.value))}
                    className="num w-full rounded-[4px] bg-white/[0.08] border border-white/[0.12] px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-[#4b8ee0]"
                  />
                </div>
              )}
              <div>
                <label htmlFor="rl-rf-input" className="flex items-center justify-between text-[11px] text-[#a9bbd3] mb-1">
                  <span>Risk-free rate (% p.a.)</span>
                  <span className="text-[10px] text-[#8fa3bf]">Sharpe / Sortino</span>
                </label>
                <input
                  id="rl-rf-input"
                  type="number"
                  min={0}
                  max={20}
                  step={0.25}
                  value={riskFreePct}
                  onChange={(e) => onChangeRf(Number(e.target.value))}
                  className="num w-full rounded-[4px] bg-white/[0.08] border border-white/[0.12] px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-[#4b8ee0]"
                />
              </div>
            </div>
          )}
        </div>

        {/* Status / Validation Alerts (always visible!) */}
        {hasPendingChanges && !draftValidationError && (
          <div className="rounded-[5px] bg-[#b7791f]/20 border border-[#d69e2e]/40 px-3 py-2 text-[11px] text-[#fae3b4] leading-snug">
            Unapplied changes. Results reflect the previous portfolio until applied.
          </div>
        )}

        {draftValidationError && (
          <div
            role="alert"
            className="rounded-[5px] bg-[#b7791f]/22 border border-[#e3a749]/45 px-3 py-2 text-[11px] text-[#fce7c0] leading-snug"
          >
            {draftValidationError}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-[5px] bg-[#b83b42]/25 border border-[#e27c82]/45 px-3 py-2 text-[11px] text-[#fcd9db] leading-snug"
          >
            {error}
          </div>
        )}

        {/* Primary Action */}
        <button
          type="button"
          onClick={() => {
            onApply();
            onCloseMobile();
          }}
          disabled={!canApply}
          title={draftValidationError ?? (loading ? "Calculating portfolio..." : "Apply and analyse portfolio")}
          className="w-full flex items-center justify-center gap-2 rounded-[5px] bg-[#2468b8] hover:bg-[#2c75ca] disabled:bg-[#2a3b55] disabled:text-[#8ea0b8] disabled:cursor-not-allowed px-3 py-2.5 text-xs font-semibold text-white transition cursor-pointer"
        >
          <Play className="w-3.5 h-3.5 fill-current" />
          {loading ? "Calculating..." : hasPendingChanges ? "Apply Portfolio" : "Analyse Portfolio"}
        </button>

        {/* Quiet disclosure */}
        <div className="mt-auto pt-3 border-t border-white/[0.08] text-[10.5px] text-[#8fa3bf] leading-relaxed">
          Capital-allocation model (daily rebalanced). Verified against NSE bhavcopy archives. 1–{maxAssets} NSE assets per run. Not investment advice.
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside
        aria-label="Portfolio builder"
        className="hidden lg:flex lg:flex-col lg:w-[296px] lg:shrink-0 bg-[#101d33] text-white lg:h-screen lg:sticky lg:top-0 border-r border-[#1b2e4d]"
      >
        {builderContent}
      </aside>

      {/* Mobile / tablet slide-over drawer */}
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-[#101d33]/60 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside
            aria-label="Portfolio builder drawer"
            className="relative z-10 w-[min(320px,90vw)] max-w-full bg-[#101d33] text-white h-full shadow-2xl border-r border-[#1b2e4d]"
          >
            {builderContent}
          </aside>
        </div>
      )}

      {/* Expandable Holdings Editor Workspace (for 10, 25, 50, 100+ holdings) */}
      {workspaceOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="fixed inset-0 bg-[#101d33]/60 backdrop-blur-[1px]"
            onClick={() => setWorkspaceOpen(false)}
            aria-hidden="true"
          />
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Expanded portfolio holdings editor"
            className="relative z-10 w-full max-w-2xl max-h-[85vh] flex flex-col rounded-[8px] border border-[var(--border-strong)] bg-white shadow-xl overflow-hidden panel-enter"
          >
            <div className="px-5 py-3.5 border-b border-[var(--border)] flex items-center justify-between gap-3 bg-[var(--surface-subtle)]">
              <div>
                <h2 className="text-sm font-semibold text-[var(--navy)]">
                  Holdings Editor ({tickers.length} selected)
                </h2>
                <p className="text-[11.5px] text-[var(--muted)]">
                  {mode === "amount"
                    ? "Enter rupee capital per security; weights calculate automatically."
                    : "Enter allocation percentages totalling 100.00%."}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setWorkspaceOpen(false)}
                aria-label="Close holdings editor"
                className="rounded p-1 text-[var(--muted)] hover:bg-[var(--surface-tint)] hover:text-[var(--text)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="px-5 py-3 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
              <div className="relative flex-1 min-w-[180px]">
                <Search className="w-3.5 h-3.5 text-[var(--muted)] absolute left-2.5 top-2 pointer-events-none" />
                <input
                  type="text"
                  value={holdingsFilter}
                  onChange={(e) => setHoldingsFilter(e.target.value)}
                  placeholder="Filter selected holdings..."
                  className="w-full rounded-[5px] border border-[var(--border)] pl-8 pr-3 py-1 text-xs focus:border-[var(--accent)] focus:outline-none"
                />
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={onEqualWeights}
                  className="rounded-[5px] border border-[var(--border)] bg-white hover:bg-[var(--surface-subtle)] px-2.5 py-1 text-[11.5px] font-medium text-[var(--text)] cursor-pointer"
                >
                  Equal split
                </button>
                <button
                  type="button"
                  onClick={onResetDefault}
                  className="rounded-[5px] border border-[var(--border)] bg-white hover:bg-[var(--surface-subtle)] px-2.5 py-1 text-[11.5px] font-medium text-[var(--text)] cursor-pointer"
                >
                  Original 5
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Security</th>
                    <th className="text-right">
                      {mode === "amount" ? "Amount (₹)" : "Weight (%)"}
                    </th>
                    {mode === "amount" && <th className="text-right">Calc. weight</th>}
                    <th className="text-center w-14">Remove</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredTickers.map((ticker) => {
                    const symbol = ticker.replace(".NS", "");
                    const label = draftNames[ticker] ?? symbol;
                    const amtVal = draftAmounts[ticker];
                    const wtVal = draftWeights[ticker];
                    const calcPct = totalInr > 0 && Number.isFinite(amtVal) && amtVal >= 0 ? (amtVal / totalInr) * 100 : 0;
                    return (
                      <tr key={ticker}>
                        <td>
                          <div className="font-medium text-[var(--navy)]">{label}</div>
                          <div className="num text-[10.5px] text-[var(--muted)]">{symbol}</div>
                        </td>
                        <td className="text-right">
                          <input
                            type="number"
                            min={0}
                            max={mode === "percent" ? 100 : undefined}
                            step={mode === "amount" ? 500 : 0.5}
                            value={
                              mode === "amount"
                                ? Number.isFinite(amtVal) ? amtVal : ""
                                : Number.isFinite(wtVal) ? wtVal : ""
                            }
                            onChange={(e) => {
                              const next = e.target.value === "" ? NaN : Number(e.target.value);
                              if (mode === "amount") onChangeAmount(ticker, next);
                              else onChangeWeight(ticker, next);
                            }}
                            className="num w-28 rounded-[4px] border border-[var(--border-strong)] px-2.5 py-1 text-right text-xs focus:border-[var(--accent)] focus:outline-none"
                          />
                        </td>
                        {mode === "amount" && (
                          <td className="text-right num text-[var(--text-secondary)]">
                            {calcPct.toFixed(2)}%
                          </td>
                        )}
                        <td className="text-center">
                          <button
                            type="button"
                            disabled={tickers.length <= minAssets}
                            onClick={() => onRemoveTicker(ticker)}
                            aria-label={`Remove ${label}`}
                            className="rounded p-1 text-[var(--muted)] hover:bg-[var(--bad-soft)] hover:text-[var(--bad)] disabled:opacity-25 cursor-pointer"
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="px-5 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)] flex flex-wrap items-center justify-between gap-3">
              <div className="text-xs">
                <span className="text-[var(--muted)]">{mode === "amount" ? "Total invested: " : "Total weight: "}</span>
                <span className={`num font-semibold ${isValid ? "text-[var(--good)]" : "text-[var(--warn)]"}`}>
                  {mode === "amount" ? (Number.isFinite(totalInr) ? fmtInr(totalInr) : "Invalid") : `${totalPct.toFixed(2)}%`}
                </span>
                {draftValidationError && (
                  <span className="block text-[11px] text-[var(--warn)] mt-0.5">{draftValidationError}</span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setWorkspaceOpen(false)}
                  className="rounded-[5px] border border-[var(--border)] bg-white px-3.5 py-1.5 text-xs font-medium text-[var(--text)] hover:bg-slate-50 cursor-pointer"
                >
                  Done editing
                </button>
                <button
                  type="button"
                  disabled={!canApply}
                  onClick={() => {
                    setWorkspaceOpen(false);
                    onApply();
                    onCloseMobile();
                  }}
                  className="rounded-[5px] bg-[#2468b8] hover:bg-[#1d579d] disabled:opacity-50 px-4 py-1.5 text-xs font-semibold text-white cursor-pointer"
                >
                  Apply Portfolio
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
