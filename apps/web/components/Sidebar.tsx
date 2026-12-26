"use client";

import { useEffect, useState } from "react";
import { RotateCcw, Plus, X, Scale, Play, Search } from "lucide-react";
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
  if (tickers.length < minAssets) return `Choose at least ${minAssets} asset${minAssets === 1 ? "" : "s"}.`;
  if (tickers.length > maxAssets) {
    return `Portfolio exceeds the current server capacity (${maxAssets} holdings). Remove ${tickers.length - maxAssets}.`;
  }

  if (mode === "amount") {
    for (const ticker of tickers) {
      const val = amounts[ticker];
      const label = names[ticker] ?? ticker.replace(".NS", "");
      if (!Number.isFinite(val)) return `Enter a valid rupee amount for ${label}. Use 0 to leave it out.`;
      if (val < 0) return `Amount for ${label} cannot be negative.`;
    }
    const total = tickers.reduce((acc, t) => acc + amounts[t], 0);
    if (!Number.isFinite(total) || total <= 0) {
      return "Total investment must be greater than INR 0.";
    }
    return null;
  }

  if (!Number.isFinite(portfolioValue) || portfolioValue <= 0) {
    return "Portfolio value must be greater than INR 0.";
  }
  for (const ticker of tickers) {
    const val = weights[ticker];
    const label = names[ticker] ?? ticker.replace(".NS", "");
    if (!Number.isFinite(val)) return `Enter a percentage for ${label}. Use 0 to leave it out.`;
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

  return (
    <aside className="w-full lg:w-[304px] lg:shrink-0 bg-[#10203c] text-white lg:min-h-screen flex flex-col border-r border-[#1b3158]">
      <div className="px-5 pt-5 pb-4 border-b border-white/10">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-lg bg-[#1b64be] flex items-center justify-center font-bold text-sm tracking-tight">
            RL
          </div>
          <div>
            <div className="text-[17px] font-bold leading-tight tracking-tight">RiskLens</div>
            <div className="text-[11px] text-slate-300">NSE Market Risk Terminal</div>
          </div>
        </div>
        {status && (
          <div className="mt-3 rounded-md bg-white/8 px-2.5 py-1.5 text-[11px] text-slate-200 flex items-center justify-between">
            <span>Data through</span>
            <span className="font-semibold text-white tabular">{status.dataThrough}</span>
          </div>
        )}
      </div>

      <div className="p-4 flex-1 flex flex-col gap-3.5 overflow-y-auto">
        {/* Mode Switcher */}
        <div>
          <span className="block text-[11px] font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
            Portfolio Input Mode
          </span>
          <div className="grid grid-cols-2 rounded-md bg-white/10 p-0.5 border border-white/15">
            <button
              type="button"
              onClick={() => onChangeMode("percent")}
              className={`rounded py-1.5 text-xs font-semibold transition cursor-pointer ${
                mode === "percent" ? "bg-[#1b64be] text-white shadow-sm" : "text-slate-300 hover:text-white"
              }`}
            >
              % Percentage
            </button>
            <button
              type="button"
              onClick={() => onChangeMode("amount")}
              className={`rounded py-1.5 text-xs font-semibold transition cursor-pointer ${
                mode === "amount" ? "bg-[#1b64be] text-white shadow-sm" : "text-slate-300 hover:text-white"
              }`}
            >
              ₹ Amount-Wise
            </button>
          </div>
        </div>

        {/* Search & Add NSE symbol */}
        <div>
          <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
            Add NSE Stock / ETF ({tickers.length} selected)
          </label>
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
            <input
              type="text"
              value={query}
              onFocus={() => setSearchOpen(true)}
              onChange={(e) => {
                setQuery(e.target.value);
                setSearchOpen(true);
              }}
              placeholder="Search INFY, ITC, NIFTYBEES..."
              className="w-full rounded-md bg-white/10 border border-white/15 pl-8 pr-3 py-1.5 text-xs text-white placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-[#3b82f6]"
            />
            {searchOpen && (
              <div className="absolute z-30 left-0 right-0 mt-1 rounded-md bg-white text-slate-900 shadow-xl border border-slate-200 max-h-56 overflow-y-auto">
                <div className="flex items-center justify-between px-2.5 py-1 border-b border-slate-100 text-[10px] text-slate-500 uppercase">
                  <span>{searching ? "Searching..." : `${matches.length} ${matches.length === 1 ? "result" : "results"}`}</span>
                  <button type="button" onClick={() => setSearchOpen(false)} className="hover:text-slate-900">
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
                      className="w-full text-left px-2.5 py-2 hover:bg-blue-50 disabled:opacity-45 disabled:hover:bg-white border-b border-slate-100 last:border-none flex items-start justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-slate-900 truncate">{entry.symbol}</div>
                        <div className="text-[11px] text-slate-500 truncate">{entry.name}</div>
                      </div>
                      <span className="text-[10px] shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-slate-600 flex items-center gap-0.5">
                        {exists ? "Added" : <><Plus className="w-2.5 h-2.5" />{entry.type}</>}
                      </span>
                    </button>
                  );
                })}
                {!searching && matches.length === 0 && (
                  <div className="px-3 py-3 text-xs text-slate-500">No matching NSE symbol.</div>
                )}
              </div>
            )}
          </div>
          {tickers.length > 25 && (
            <p className="text-[10px] text-amber-200 mt-1">
              Large portfolio ({tickers.length}): uncached stocks fetch sequentially; charts show top holdings.
            </p>
          )}
        </div>

        {/* Optional total portfolio value in Percent mode */}
        {mode === "percent" ? (
          <div>
            <label className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-300 mb-1">
              <span>Portfolio Value (₹)</span>
              <span className="text-[10px] font-normal normal-case text-slate-400">
                {Number.isFinite(draftPortfolioValue) && draftPortfolioValue > 0 ? fmtInr(draftPortfolioValue) : "—"}
              </span>
            </label>
            <input
              type="number"
              min={1}
              step={1000}
              aria-label="Portfolio value in rupees"
              value={Number.isFinite(draftPortfolioValue) ? draftPortfolioValue : ""}
              onChange={(e) => onChangePortfolioValue(e.target.value === "" ? NaN : Number(e.target.value))}
              className="w-full rounded-md bg-white/10 border border-white/15 px-3 py-1.5 text-xs text-white tabular focus:outline-none focus:ring-2 focus:ring-[#3b82f6]"
            />
          </div>
        ) : (
          <div className="rounded-md bg-[#1b64be]/25 border border-[#3b82f6]/40 px-3 py-2 flex items-center justify-between">
            <span className="text-[11px] font-medium text-blue-100">Total Investment</span>
            <span className="text-sm font-bold text-white tabular">
              {Number.isFinite(totalInr) && totalInr >= 0 ? fmtInr(totalInr) : "Invalid"}
            </span>
          </div>
        )}

        {/* Holdings list */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
              {mode === "amount" ? "Amount Invested (₹)" : "Allocation (%)"}
            </span>
            <span className={`text-[11px] font-semibold tabular ${isValid ? "text-emerald-300" : "text-amber-300"}`}>
              {mode === "amount" ? `${tickers.length} holding${tickers.length === 1 ? "" : "s"}` : `Total: ${totalPct.toFixed(2)}%`}
            </span>
          </div>

          {tickers.length > 8 && (
            <input
              type="text"
              value={holdingsFilter}
              onChange={(e) => setHoldingsFilter(e.target.value)}
              placeholder="Filter holdings..."
              className="w-full mb-2 rounded bg-white/8 border border-white/12 px-2.5 py-1 text-[11px] text-white placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-[#3b82f6]"
            />
          )}

          <div className="space-y-1.5 max-h-[300px] overflow-y-auto pr-0.5">
            {filteredTickers.map((ticker) => {
              const label = draftNames[ticker] ?? ticker.replace(".NS", "");
              const amtVal = draftAmounts[ticker];
              const calcPct = totalInr > 0 && Number.isFinite(amtVal) && amtVal >= 0 ? (amtVal / totalInr) * 100 : 0;
              return (
                <div key={ticker} className="flex items-center gap-2 bg-white/6 rounded-md px-2.5 py-1.5 border border-white/10">
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-medium text-white truncate">{label}</div>
                    <div className="text-[10px] text-slate-400 truncate">
                      {ticker.replace(".NS", "")}
                      {mode === "amount" && Number.isFinite(calcPct) ? ` · ${calcPct.toFixed(1)}%` : ""}
                    </div>
                  </div>
                  {mode === "amount" ? (
                    <input
                      type="number"
                      min={0}
                      step={500}
                      aria-label={`${label} amount in rupees`}
                      value={Number.isFinite(amtVal) ? amtVal : ""}
                      onChange={(e) => onChangeAmount(ticker, e.target.value === "" ? NaN : Number(e.target.value))}
                      className="w-[82px] rounded bg-white/12 border border-white/15 px-2 py-1 text-right text-xs tabular text-white focus:outline-none focus:ring-2 focus:ring-[#3b82f6]"
                    />
                  ) : (
                    <input
                      type="number"
                      min={0}
                      max={100}
                      step={0.5}
                      aria-label={`${label} allocation percentage`}
                      value={Number.isFinite(draftWeights[ticker]) ? draftWeights[ticker] : ""}
                      onChange={(e) => onChangeWeight(ticker, e.target.value === "" ? NaN : Number(e.target.value))}
                      className="w-[68px] rounded bg-white/12 border border-white/15 px-2 py-1 text-right text-xs tabular text-white focus:outline-none focus:ring-2 focus:ring-[#3b82f6]"
                    />
                  )}
                  <button
                    type="button"
                    disabled={tickers.length <= minAssets}
                    onClick={() => onRemoveTicker(ticker)}
                    title={`Remove ${label}`}
                    className="text-slate-400 hover:text-white disabled:opacity-25 p-0.5"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            })}
            {filteredTickers.length === 0 && (
              <div className="text-[11px] text-slate-400 px-2 py-2">No holdings match filter.</div>
            )}
          </div>
        </div>

        {/* Risk-free rate */}
        <div>
          <label className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-300 mb-1">
            <span>Risk-free rate (% p.a.)</span>
            <span className="text-[10px] font-normal normal-case text-slate-400">Sharpe / Sortino</span>
          </label>
          <input
            type="number"
            min={0}
            max={20}
            step={0.25}
            value={riskFreePct}
            onChange={(e) => onChangeRf(Number(e.target.value))}
            className="w-full rounded-md bg-white/10 border border-white/15 px-3 py-1.5 text-xs text-white tabular focus:outline-none focus:ring-2 focus:ring-[#3b82f6]"
          />
        </div>

        {/* Quick actions */}
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={onEqualWeights}
            className="flex items-center justify-center gap-1.5 rounded-md bg-white/10 hover:bg-white/16 border border-white/15 px-2.5 py-1.5 text-[11px] font-medium transition cursor-pointer"
          >
            <Scale className="w-3.5 h-3.5" /> Equal split
          </button>
          <button
            type="button"
            onClick={onResetDefault}
            className="flex items-center justify-center gap-1.5 rounded-md bg-white/10 hover:bg-white/16 border border-white/15 px-2.5 py-1.5 text-[11px] font-medium transition cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Original 5
          </button>
        </div>

        {hasPendingChanges && (
          <div className="rounded-md bg-amber-400/18 border border-amber-300/40 px-3 py-2 text-[11px] text-amber-100 leading-relaxed">
            <strong className="text-amber-200">Pending edits</strong> — charts still show your last applied portfolio
            until you click <strong>Analyse Portfolio</strong>.
          </div>
        )}

        {draftValidationError && (
          <div
            role="alert"
            className="rounded-md bg-amber-500/20 border border-amber-400/45 px-3 py-2 text-[11px] text-amber-100 leading-relaxed"
          >
            {draftValidationError}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-md bg-red-500/20 border border-red-400/40 px-3 py-2 text-[11px] text-red-100 leading-relaxed"
          >
            {error}
          </div>
        )}

        <button
          type="button"
          onClick={onApply}
          disabled={!canApply}
          title={draftValidationError ?? (loading ? "Calculating portfolio..." : "Analyse edited portfolio")}
          className="w-full flex items-center justify-center gap-2 rounded-md bg-[#1b64be] hover:bg-[#2374d6] disabled:bg-slate-600 disabled:text-slate-300 disabled:opacity-75 disabled:cursor-not-allowed px-3 py-2.5 text-xs font-semibold shadow-sm transition cursor-pointer"
        >
          <Play className="w-3.5 h-3.5 fill-current" />
          {loading ? "Calculating..." : "Analyse Portfolio"}
        </button>

        <div className="mt-auto pt-3 border-t border-white/10 text-[10.5px] text-slate-300 leading-relaxed">
          <strong className="text-white">Capital allocation model.</strong>{" "}
          {mode === "amount"
            ? "Amount mode converts entered rupees into fixed daily-rebalanced weights — not verified share lots or realised personal returns. "
            : ""}
          Yahoo Finance data verified against NSE bhavcopy. Supports 1–{maxAssets} NSE assets per run. Not investment advice.
        </div>
      </div>
    </aside>
  );
}
