"use client";

import { useState } from "react";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, AreaChart, Area, XAxis, YAxis, CartesianGrid } from "recharts";
import { X } from "lucide-react";
import type { PortfolioMode, PortfolioPayload } from "@/lib/types";
import { ASSET_COLORS, fmtDate, fmtInr, fmtPct, fmtRatio, shortDateAxis } from "@/lib/format";

interface OverviewTabProps {
  data: PortfolioPayload;
  mode: PortfolioMode;
  draftWeights: Record<string, number>;
  draftAmounts: Record<string, number>;
  onChangeWeight: (ticker: string, value: number) => void;
  onChangeAmount: (ticker: string, value: number) => void;
  onRemoveTicker: (ticker: string) => void;
}

const PAGE_SIZE = 25;

export function OverviewTab({
  data,
  mode,
  draftWeights,
  draftAmounts,
  onChangeWeight,
  onChangeAmount,
  onRemoveTicker,
}: OverviewTabProps) {
  const { headline, holdings, meta, wealthSeries, concentration } = data;
  const [tableQuery, setTableQuery] = useState("");
  const [showAllRows, setShowAllRows] = useState(false);

  // Donut displays Top 10 + Others slice so 25/50/100+ holdings stay readable.
  const sortedHoldings = [...holdings].sort((a, b) => b.weight - a.weight);
  const topSlice = sortedHoldings.slice(0, 10);
  const restSlice = sortedHoldings.slice(10);
  const donut = topSlice.map((h, i) => ({
    name: h.name,
    value: Number((h.weight * 100).toFixed(2)),
    color: ASSET_COLORS[i % ASSET_COLORS.length],
  }));
  if (restSlice.length > 0) {
    donut.push({
      name: `Others (${restSlice.length} holdings)`,
      value: Number((restSlice.reduce((acc, h) => acc + h.weight, 0) * 100).toFixed(2)),
      color: "#94a3b8",
    });
  }

  const preview = wealthSeries.filter((_, i) => i % 4 === 0 || i === wealthSeries.length - 1);

  const filteredHoldings = sortedHoldings.filter((h) => {
    if (!tableQuery.trim()) return true;
    const q = tableQuery.toLowerCase();
    return h.symbol.toLowerCase().includes(q) || h.name.toLowerCase().includes(q) || h.assetClass.toLowerCase().includes(q);
  });
  const visibleRows = showAllRows ? filteredHoldings : filteredHoldings.slice(0, PAGE_SIZE);
  const canRemove = Object.keys(mode === "amount" ? draftAmounts : draftWeights).length > 1;

  const concBadge =
    concentration.label === "Diversified"
      ? "bg-emerald-50 text-emerald-700"
      : concentration.label === "Moderate"
      ? "bg-amber-50 text-amber-800"
      : "bg-red-50 text-red-700";

  return (
    <div className="space-y-5">
      {/* KPI grid (8 compact cards covering investment, return, risk, 99%/95% VaR & ES, concentration) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="card kpi-card border-l-4 border-l-[#10203c]">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              Total investment
            </span>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-700">
              {meta.holdingCount} holding{meta.holdingCount === 1 ? "" : "s"}
            </span>
          </div>
          <div className="text-2xl font-bold text-[#10203c] tabular">{fmtInr(meta.portfolioValueInr)}</div>
          <div className="text-[11.5px] text-[var(--muted)]">
            {meta.mode === "amount" ? "Amount-wise capital allocation" : "Percentage mode (hypothetical ₹)"}
          </div>
        </div>

        <div className="card kpi-card">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              Annualised return
            </span>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
              Historical
            </span>
          </div>
          <div className="text-2xl font-bold text-[#10203c] tabular">{fmtPct(headline.annualisedReturn, 1)}</div>
          <div className="text-[11.5px] text-[var(--muted)]">
            Total {fmtPct(headline.totalReturn, 1)} · {meta.tradingDays.toLocaleString("en-IN")} days
          </div>
        </div>

        <div className="card kpi-card">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              Annualised volatility
            </span>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
              Historical
            </span>
          </div>
          <div className="text-2xl font-bold text-[#10203c] tabular">{fmtPct(headline.annualisedVolatility, 1)}</div>
          <div className="text-[11.5px] text-[var(--muted)]">
            Sharpe {fmtRatio(headline.sharpe)} · Sortino {fmtRatio(headline.sortino)}
          </div>
        </div>

        <div className="card kpi-card">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              Maximum drawdown
            </span>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
              Historical
            </span>
          </div>
          <div className="text-2xl font-bold text-[#b91c1c] tabular">{fmtPct(headline.maxDrawdown, 1)}</div>
          <div className="text-[11.5px] text-[var(--muted)]">
            {fmtDate(headline.drawdownPeak)} → {fmtDate(headline.drawdownTrough)}
          </div>
        </div>

        <div className="card kpi-card border-l-4 border-l-[#1b64be]">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              99% / 95% 1d VaR (252d)
            </span>
            <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-medium text-[#1b64be]">
              Estimate
            </span>
          </div>
          <div className="text-xl font-bold text-[#1b64be] tabular">
            {fmtPct(headline.var99Historical, 2)} · {fmtInr(headline.var99HistoricalInr)}
          </div>
          <div className="text-[11.5px] text-[var(--muted)] tabular">
            95%: {fmtPct(headline.var95Historical, 2)} ({fmtInr(headline.var95HistoricalInr)})
          </div>
        </div>

        <div className="card kpi-card border-l-4 border-l-[#6a4ce2]">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              99% / 95% 1d ES (252d)
            </span>
            <span className="rounded-full bg-violet-50 px-2 py-0.5 text-[10px] font-medium text-[#6a4ce2]">
              Estimate
            </span>
          </div>
          <div className="text-xl font-bold text-[#6a4ce2] tabular">
            {fmtPct(headline.es99Historical, 2)} · {fmtInr(headline.es99HistoricalInr)}
          </div>
          <div className="text-[11.5px] text-[var(--muted)] tabular">
            95%: {fmtPct(headline.es95Historical, 2)} ({fmtInr(headline.es95HistoricalInr)})
          </div>
        </div>

        <div className="card kpi-card">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              Largest risk driver
            </span>
            <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800">
              Vol share
            </span>
          </div>
          <div className="text-xl font-bold text-[#10203c] truncate">{headline.largestRiskContributor}</div>
          <div className="text-[11.5px] text-[var(--muted)]">
            {fmtPct(headline.largestRiskShare, 1)} of risk · Calmar {fmtRatio(headline.calmar)}
          </div>
        </div>

        <div className="card kpi-card">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              Concentration risk
            </span>
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${concBadge}`}>
              {concentration.label}
            </span>
          </div>
          <div className="text-xl font-bold text-[#10203c] tabular">
            HHI {concentration.hhiWeight.toFixed(2)}
          </div>
          <div className="text-[11.5px] text-[var(--muted)] tabular">
            Eff. N: {concentration.effectiveNWeight?.toFixed(1) ?? "—"} · Top 1: {fmtPct(concentration.top1Weight, 1)}
          </div>
        </div>
      </div>

      {/* Allocation chart + Growth sparkline */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="card p-5 xl:col-span-5 flex flex-col">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#10203c]">Allocation Breakdown</h3>
            {restSlice.length > 0 && (
              <span className="text-[10px] rounded-full bg-slate-100 px-2 py-0.5 text-slate-600">
                Top 10 + Others ({restSlice.length})
              </span>
            )}
          </div>
          <p className="text-xs text-[var(--muted)] mt-0.5">
            Total {fmtInr(meta.portfolioValueInr)} · fixed-weight daily-rebalanced model
          </p>
          <div className="h-[250px] mt-2">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={donut} dataKey="value" nameKey="name" innerRadius={58} outerRadius={92} paddingAngle={1.5}>
                  {donut.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip formatter={(val: number) => [`${val.toFixed(2)}%`, "Weight"]} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-[var(--muted)]">
            {donut.slice(0, 6).map((d) => (
              <span key={d.name} className="inline-flex items-center gap-1 whitespace-nowrap">
                <span className="w-2 h-2 rounded-sm" style={{ background: d.color }} />
                {d.name.length > 16 ? `${d.name.slice(0, 15)}…` : d.name} ({d.value.toFixed(1)}%)
              </span>
            ))}
          </div>
        </div>

        <div className="card p-5 xl:col-span-7 flex flex-col">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#10203c]">Growth of INR 100 (Historical Back-Test of Weights)</h3>
              <p className="text-xs text-[var(--muted)] mt-0.5">
                {fmtDate(meta.firstDate)} to {fmtDate(meta.dataThrough)} · Dividends reinvested · Zero transaction costs
              </p>
            </div>
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-medium text-slate-600 shrink-0">
              No forecast implied
            </span>
          </div>
          <div className="h-[265px] mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={preview} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="ovGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#1b64be" stopOpacity={0.22} />
                    <stop offset="95%" stopColor="#1b64be" stopOpacity={0.01} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={42} tick={{ fontSize: 11, fill: "#5a6b84" }} />
                <YAxis tick={{ fontSize: 11, fill: "#5a6b84" }} width={48} />
                <Tooltip
                  labelFormatter={(l) => fmtDate(String(l))}
                  formatter={(v: number) => [`INR ${v.toFixed(1)}`, "Portfolio"]}
                />
                <Area type="monotone" dataKey="Portfolio" stroke="#1b64be" strokeWidth={2} fill="url(#ovGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-3 rounded-lg bg-blue-50/70 border border-blue-200/70 px-3.5 py-2 text-xs text-slate-700 leading-relaxed">
            <strong>Important:</strong> 99% VaR is an estimated loss threshold — <em>not</em> the maximum possible loss.
            Amount mode reflects capital allocation weights, not verified share lots or realised personal returns.
          </div>
        </div>
      </div>

      {/* Editable, searchable Portfolio Holdings Table */}
      <div className="card p-5 overflow-x-auto">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div>
            <h3 className="text-sm font-semibold text-[#10203c]">
              Portfolio Holdings ({holdings.length} holding{holdings.length === 1 ? "" : "s"})
            </h3>
            <p className="text-xs text-[var(--muted)]">
              Edit {mode === "amount" ? "₹ amounts" : "allocation %"} inline, then click <strong>Analyse Portfolio</strong> in the sidebar to apply changes.
            </p>
          </div>
          <input
            type="text"
            value={tableQuery}
            onChange={(e) => setTableQuery(e.target.value)}
            placeholder="Search symbol, name, class..."
            className="rounded-md border border-[var(--border)] px-3 py-1.5 text-xs w-60"
          />
        </div>

        <table className="data-table">
          <thead>
            <tr>
              <th>Stock</th>
              <th>Class</th>
              <th className="text-right">Amount Invested</th>
              <th className="text-right">Allocation %</th>
              <th className="text-right">Risk Contribution %</th>
              <th className="text-center">Remove</th>
            </tr>
          </thead>
          <tbody>
            {visibleRows.map((h) => {
              const inDraft = mode === "amount" ? h.ticker in draftAmounts : h.ticker in draftWeights;
              return (
                <tr key={h.ticker}>
                  <td className="font-medium text-slate-900">
                    <div>{h.name}</div>
                    <div className="text-[10.5px] font-normal text-[var(--muted)]">{h.symbol}</div>
                  </td>
                  <td className="text-[var(--muted)] whitespace-nowrap">{h.assetClass}</td>
                  <td className="text-right whitespace-nowrap">
                    {mode === "amount" && inDraft ? (
                      <input
                        type="number"
                        min={0}
                        step={500}
                        aria-label={`Table amount for ${h.symbol}`}
                        value={Number.isFinite(draftAmounts[h.ticker]) ? draftAmounts[h.ticker] : ""}
                        onChange={(e) => onChangeAmount(h.ticker, e.target.value === "" ? NaN : Number(e.target.value))}
                        className="w-28 rounded border border-[var(--border)] px-2 py-1 text-right text-xs tabular"
                      />
                    ) : (
                      fmtInr(h.amountInr)
                    )}
                  </td>
                  <td className="text-right whitespace-nowrap">
                    {mode === "percent" && inDraft ? (
                      <input
                        type="number"
                        min={0}
                        max={100}
                        step={0.5}
                        aria-label={`Table allocation for ${h.symbol}`}
                        value={Number.isFinite(draftWeights[h.ticker]) ? draftWeights[h.ticker] : ""}
                        onChange={(e) => onChangeWeight(h.ticker, e.target.value === "" ? NaN : Number(e.target.value))}
                        className="w-20 rounded border border-[var(--border)] px-2 py-1 text-right text-xs tabular"
                      />
                    ) : (
                      fmtPct(h.weight, 2)
                    )}
                  </td>
                  <td className="text-right font-semibold whitespace-nowrap">{fmtPct(h.shareOfRisk, 2)}</td>
                  <td className="text-center">
                    <button
                      type="button"
                      disabled={!canRemove || !inDraft}
                      onClick={() => onRemoveTicker(h.ticker)}
                      title={`Remove ${h.symbol}`}
                      className="inline-flex items-center justify-center rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-700 disabled:opacity-25 disabled:hover:bg-transparent cursor-pointer"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            <tr className="bg-slate-50 font-semibold text-[#10203c]">
              <td colSpan={2}>Total (active applied portfolio)</td>
              <td className="text-right whitespace-nowrap">{fmtInr(meta.portfolioValueInr)}</td>
              <td className="text-right whitespace-nowrap">100.00%</td>
              <td className="text-right whitespace-nowrap">100.00%</td>
              <td />
            </tr>
          </tfoot>
        </table>

        {filteredHoldings.length > PAGE_SIZE && (
          <div className="mt-3 flex items-center justify-between text-xs text-[var(--muted)]">
            <span>
              Showing {visibleRows.length} of {filteredHoldings.length} holdings
            </span>
            <button
              type="button"
              onClick={() => setShowAllRows((s) => !s)}
              className="font-semibold text-[#1b64be] hover:underline cursor-pointer"
            >
              {showAllRows ? `Show top ${PAGE_SIZE}` : `Show all ${filteredHoldings.length} holdings`}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
