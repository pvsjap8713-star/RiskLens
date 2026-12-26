"use client";

import { useEffect, useState } from "react";
import { RotateCcw, Plus, X, Scale, Play, Search } from "lucide-react";
import type { DataStatus, SymbolEntry } from "@/lib/types";

interface SidebarProps {
  status: DataStatus | null;
  draftWeights: Record<string, number>;
  draftNames: Record<string, string>;
  hasPendingChanges: boolean;
  riskFreePct: number;
  loading: boolean;
  error: string | null;
  onChangeWeight: (ticker: string, value: number) => void;
  onRemoveTicker: (ticker: string) => void;
  onAddSymbol: (entry: SymbolEntry) => void;
  onEqualWeights: () => void;
  onResetDefault: () => void;
  onChangeRf: (pct: number) => void;
  onApply: () => void;
}

function validateDraft(
  weights: Record<string, number>,
  names: Record<string, string>,
  minAssets: number,
  maxAssets: number,
): string | null {
  const tickers = Object.keys(weights);
  if (tickers.length < minAssets) return `Choose at least ${minAssets} assets.`;
  if (tickers.length > maxAssets) return `Choose at most ${maxAssets} assets.`;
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
  draftWeights,
  draftNames,
  hasPendingChanges,
  riskFreePct,
  loading,
  error,
  onChangeWeight,
  onRemoveTicker,
  onAddSymbol,
  onEqualWeights,
  onResetDefault,
  onChangeRf,
  onApply,
}: SidebarProps) {
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<SymbolEntry[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);

  const tickers = Object.keys(draftWeights);
  const total = tickers.reduce((acc, t) => acc + (Number.isFinite(draftWeights[t]) ? draftWeights[t] : 0), 0);
  const maxAssets = status?.maxAssets ?? 7;
  const minAssets = status?.minAssets ?? 2;
  const draftValidationError = validateDraft(draftWeights, draftNames, minAssets, maxAssets);
  const sumValid = draftValidationError === null;
  const canApply = !loading && draftValidationError === null;

  useEffect(() => {
    if (!searchOpen) return;
    const handle = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await fetch(`/api/v1/symbols?q=${encodeURIComponent(query)}&limit=12`);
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
    <aside className="w-full lg:w-[292px] lg:shrink-0 bg-[#10203c] text-white lg:min-h-screen flex flex-col border-r border-[#1b3158]">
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

      <div className="p-4 flex-1 flex flex-col gap-4 overflow-y-auto">
        {/* Search & Add NSE symbol */}
        <div>
          <label className="block text-[11px] font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
            Add NSE Stock / ETF ({tickers.length}/{maxAssets})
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
              placeholder="Search INFY, NIFTYBEES..."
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
                  const exists = tk in draftWeights;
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
        </div>

        {/* Holdings weights */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
              Allocation (%)
            </span>
            <span className={`text-[11px] font-semibold tabular ${sumValid ? "text-emerald-300" : "text-amber-300"}`}>
              Total: {total.toFixed(2)}%
            </span>
          </div>
          <div className="space-y-2">
            {tickers.map((ticker) => {
              const label = draftNames[ticker] ?? ticker.replace(".NS", "");
              return (
                <div key={ticker} className="flex items-center gap-2 bg-white/6 rounded-md px-2.5 py-1.5 border border-white/10">
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-medium text-white truncate">{label}</div>
                    <div className="text-[10px] text-slate-400 truncate">{ticker.replace(".NS", "")}</div>
                  </div>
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
          </div>
        </div>

        {/* Risk-free rate */}
        <div>
          <label className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-300 mb-1.5">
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
            className="flex items-center justify-center gap-1.5 rounded-md bg-white/10 hover:bg-white/16 border border-white/15 px-2.5 py-1.5 text-[11px] font-medium transition"
          >
            <Scale className="w-3.5 h-3.5" /> Equal weights
          </button>
          <button
            type="button"
            onClick={onResetDefault}
            className="flex items-center justify-center gap-1.5 rounded-md bg-white/10 hover:bg-white/16 border border-white/15 px-2.5 py-1.5 text-[11px] font-medium transition"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Original 5
          </button>
        </div>

        {hasPendingChanges && (
          <div className="rounded-md bg-amber-400/18 border border-amber-300/40 px-3 py-2 text-[11px] text-amber-100 leading-relaxed">
            <strong className="text-amber-200">Pending edits</strong> — charts still show your last applied portfolio
            until you click <strong>Apply Portfolio</strong>.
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
          title={draftValidationError ?? (loading ? "Calculating portfolio..." : "Apply edited portfolio")}
          className="w-full flex items-center justify-center gap-2 rounded-md bg-[#1b64be] hover:bg-[#2374d6] disabled:bg-slate-600 disabled:text-slate-300 disabled:opacity-75 disabled:cursor-not-allowed px-3 py-2.5 text-xs font-semibold shadow-sm transition cursor-pointer"
        >
          <Play className="w-3.5 h-3.5 fill-current" />
          {loading ? "Calculating..." : "Apply Portfolio"}
        </button>

        <div className="mt-auto pt-3 border-t border-white/10 text-[10.5px] text-slate-300 leading-relaxed">
          <strong className="text-white">Personal / Educational Demo.</strong> Real Yahoo Finance prices cross-checked with
          NSE bhavcopy. Not real-time data and not investment advice. Long-only, {minAssets}–{maxAssets} NSE assets.
        </div>
      </div>
    </aside>
  );
}
