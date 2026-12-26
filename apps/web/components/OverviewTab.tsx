"use client";

import { useState } from "react";
import {
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowRight, Search, X } from "lucide-react";
import type { PortfolioMode, PortfolioPayload, TabId } from "@/lib/types";
import {
  ASSET_COLORS,
  CHART_AXIS,
  CHART_GRID,
  fmtDate,
  fmtInr,
  fmtPct,
  fmtRatio,
  shortDateAxis,
} from "@/lib/format";
import { ChartTooltip } from "./ui/ChartTooltip";
import { MetricHelp } from "./ui/MetricHelp";

interface OverviewTabProps {
  data: PortfolioPayload;
  mode: PortfolioMode;
  draftWeights: Record<string, number>;
  draftAmounts: Record<string, number>;
  onChangeWeight: (ticker: string, value: number) => void;
  onChangeAmount: (ticker: string, value: number) => void;
  onRemoveTicker: (ticker: string) => void;
  onOpenTab: (tab: TabId) => void;
}

const PAGE_SIZE = 20;

export function OverviewTab({
  data,
  mode,
  draftWeights,
  draftAmounts,
  onChangeWeight,
  onChangeAmount,
  onRemoveTicker,
  onOpenTab,
}: OverviewTabProps) {
  const { headline, holdings, meta, wealthSeries, concentration, riskContributions, takeaways } = data;
  const [tableQuery, setTableQuery] = useState("");
  const [showAllRows, setShowAllRows] = useState(false);

  const sortedHoldings = [...holdings].sort((a, b) => b.weight - a.weight);
  const useBars = holdings.length > 8;
  const topSlice = sortedHoldings.slice(0, useBars ? 10 : 8);
  const restSlice = sortedHoldings.slice(useBars ? 10 : 8);

  const allocItems = topSlice.map((h, i) => ({
    symbol: h.symbol,
    name: h.name,
    weightPct: Number((h.weight * 100).toFixed(2)),
    amountInr: h.amountInr,
    color: ASSET_COLORS[i % ASSET_COLORS.length],
  }));
  if (restSlice.length > 0) {
    allocItems.push({
      symbol: `Others`,
      name: `Others (${restSlice.length} holdings)`,
      weightPct: Number((restSlice.reduce((acc, h) => acc + h.weight, 0) * 100).toFixed(2)),
      amountInr: restSlice.reduce((acc, h) => acc + h.amountInr, 0),
      color: "#94a3b8",
    });
  }

  const preview = wealthSeries.filter((_, i) => i % 4 === 0 || i === wealthSeries.length - 1);

  // Top 6 holdings for crisp Capital vs Risk Share comparison
  const riskBars = [...riskContributions]
    .sort((a, b) => b.shareOfRisk - a.shareOfRisk)
    .slice(0, 6);
  const maxBarPct = Math.max(
    1,
    ...riskBars.map((r) => Math.max(r.weight * 100, r.shareOfRisk * 100)),
  );

  // Real-data factual insights (no invented figures, no investment recommendations)
  const insightLines: string[] = [];
  if (takeaways && takeaways.length > 0) {
    insightLines.push(...takeaways.slice(0, 2));
  } else if (holdings.length >= 2) {
    const topRisk = [...holdings].sort((a, b) => b.shareOfRisk - a.shareOfRisk)[0];
    if (topRisk) {
      insightLines.push(
        `${topRisk.name} represents ${fmtPct(topRisk.weight, 1)} of invested capital but contributes ${fmtPct(topRisk.shareOfRisk, 1)} of estimated portfolio volatility.`,
      );
    }
  }
  insightLines.push(
    `Historical maximum drawdown was ${fmtPct(headline.maxDrawdown, 1)} (${fmtDate(headline.drawdownPeak)} to ${fmtDate(headline.drawdownTrough)}).`,
  );
  if (holdings.length >= 2) {
    insightLines.push(
      `Portfolio concentration is ${concentration.label.toLowerCase()} with HHI ${concentration.hhiWeight.toFixed(2)} (effective N of ${concentration.effectiveNWeight?.toFixed(1) ?? "—"} holdings).`,
    );
  }
  const finalInsights = insightLines.slice(0, 3);

  const filteredHoldings = sortedHoldings.filter((h) => {
    if (!tableQuery.trim()) return true;
    const q = tableQuery.toLowerCase();
    return (
      h.symbol.toLowerCase().includes(q) ||
      h.name.toLowerCase().includes(q) ||
      h.assetClass.toLowerCase().includes(q)
    );
  });
  const visibleRows = showAllRows ? filteredHoldings : filteredHoldings.slice(0, PAGE_SIZE);
  const canRemove = Object.keys(mode === "amount" ? draftAmounts : draftWeights).length > 1;

  const concStyle =
    concentration.label === "Diversified"
      ? "text-[var(--good)]"
      : concentration.label === "Moderate"
      ? "text-[var(--warn)]"
      : "text-[var(--bad)]";

  return (
    <div className="space-y-5">
      {/* Section B: Primary Financial Metrics Bar (unified research desk strip, VaR emphasised) */}
      <div className="card overflow-hidden">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 divide-y sm:divide-y-0 lg:divide-x divide-[var(--border)]">
          {/* 1. Total investment */}
          <div className="p-4 sm:border-r lg:border-r-0 border-[var(--border)] flex flex-col justify-between gap-2.5 min-w-0">
            <div className="flex items-center justify-between gap-1">
              <span className="text-[11px] font-medium text-[var(--muted)] whitespace-nowrap">Total value</span>
              <span className="text-[10px] text-[var(--muted)] num whitespace-nowrap">{meta.holdingCount} asset{meta.holdingCount === 1 ? "" : "s"}</span>
            </div>
            <div className="num text-[21px] font-semibold tracking-tight text-[var(--navy)] leading-none">
              {fmtInr(meta.portfolioValueInr)}
            </div>
            <div className="text-[11px] text-[var(--muted)] truncate">
              {meta.mode === "amount" ? "Amount-wise mode" : "Base portfolio value"}
            </div>
          </div>

          {/* 2. Annualised return */}
          <div className="p-4 flex flex-col justify-between gap-2.5 min-w-0">
            <div className="flex items-center justify-between gap-1">
              <span className="text-[11px] font-medium text-[var(--muted)] inline-flex items-center gap-1 whitespace-nowrap">
                Ann. return
                <MetricHelp
                  title="Annualised Return"
                  body="Geometric compound annual return computed from historical daily simple returns (252 trading days/year), assuming daily rebalancing and zero transaction costs."
                />
              </span>
              <span className="text-[10px] text-[var(--muted)]">Hist.</span>
            </div>
            <div
              className={`num text-[21px] font-semibold tracking-tight leading-none ${
                headline.annualisedReturn >= 0 ? "text-[var(--navy)]" : "text-[var(--bad)]"
              }`}
            >
              {fmtPct(headline.annualisedReturn, 1)}
            </div>
            <div className="text-[11px] text-[var(--muted)] num whitespace-nowrap">
              Total {fmtPct(headline.totalReturn, 1)} · {meta.tradingDays.toLocaleString("en-IN")}d
            </div>
          </div>

          {/* 3. Annualised volatility */}
          <div className="p-4 sm:border-r lg:border-r-0 sm:border-t lg:border-t-0 border-[var(--border)] flex flex-col justify-between gap-2.5 min-w-0">
            <div className="flex items-center justify-between gap-1">
              <span className="text-[11px] font-medium text-[var(--muted)] inline-flex items-center gap-1 whitespace-nowrap">
                Ann. volatility
                <MetricHelp
                  title="Annualised Volatility"
                  body="Standard deviation of daily portfolio returns scaled by √252. Measures dispersion of returns, not downside loss alone."
                />
              </span>
              <span className="text-[10px] text-[var(--muted)]">Hist.</span>
            </div>
            <div className="num text-[21px] font-semibold tracking-tight text-[var(--navy)] leading-none">
              {fmtPct(headline.annualisedVolatility, 1)}
            </div>
            <div className="text-[11px] text-[var(--muted)] num whitespace-nowrap">
              252 trading days/yr
            </div>
          </div>

          {/* 4. Maximum drawdown */}
          <div className="p-4 sm:border-t lg:border-t-0 border-[var(--border)] flex flex-col justify-between gap-2.5 min-w-0">
            <div className="flex items-center justify-between gap-1">
              <span className="text-[11px] font-medium text-[var(--muted)] inline-flex items-center gap-1 whitespace-nowrap">
                Max drawdown
                <MetricHelp
                  title="Maximum Drawdown"
                  body="The largest historical peak-to-trough decline during the selected analysis period, assuming daily rebalancing."
                />
              </span>
              <span className="text-[10px] text-[var(--muted)]">Hist.</span>
            </div>
            <div className="num text-[21px] font-semibold tracking-tight text-[var(--bad)] leading-none">
              {fmtPct(headline.maxDrawdown, 1)}
            </div>
            <div className="text-[11px] text-[var(--muted)] num whitespace-nowrap" title={`${fmtDate(headline.drawdownPeak)} → ${fmtDate(headline.drawdownTrough)}`}>
              {headline.drawdownPeak ? shortDateAxis(headline.drawdownPeak) : "—"} → {headline.drawdownTrough ? shortDateAxis(headline.drawdownTrough) : "—"}
            </div>
          </div>

          {/* 5. Headline 99% 1-Day VaR (primary risk emphasis) */}
          <div className="p-4 sm:col-span-2 lg:col-span-1 bg-[var(--accent-soft)] border-t-2 lg:border-t-0 lg:border-l-[3px] border-[var(--accent)] flex flex-col justify-between gap-2 min-w-0">
            <div className="flex items-center justify-between gap-1">
              <span className="text-[11px] font-semibold text-[var(--navy)] inline-flex items-center gap-1 whitespace-nowrap">
                99% 1d VaR
                <MetricHelp
                  title="Value at Risk (99%, 1-day)"
                  body="An estimated one-day loss threshold at 99% confidence using Historical Simulation (252-day window). Larger losses remain possible."
                />
              </span>
              <span className="text-[10px] font-semibold text-[var(--accent)] num whitespace-nowrap">252d est.</span>
            </div>
            <div className="flex items-baseline gap-2 flex-wrap">
              <span className="num text-[21px] font-semibold tracking-tight text-[var(--accent)] leading-none">
                {fmtPct(headline.var99Historical, 2)}
              </span>
              <span className="num text-[12px] font-medium text-[var(--navy)]">
                {fmtInr(headline.var99HistoricalInr)}
              </span>
            </div>
            <div className="text-[11px] text-[var(--text-secondary)] num whitespace-nowrap">
              95%: {fmtPct(headline.var95Historical, 2)} · {fmtInr(headline.var95HistoricalInr)}
            </div>
          </div>
        </div>

        {/* Supporting secondary metrics strip */}
        <div className="border-t border-[var(--border)] bg-[var(--surface-subtle)] px-4 sm:px-5 py-2.5 flex flex-wrap items-center gap-x-6 gap-y-2 text-[11.5px]">
          <div className="inline-flex items-center gap-1.5">
            <span className="text-[var(--muted)]">99% 1d ES</span>
            <MetricHelp
              title="Expected Shortfall (99%, 1-day)"
              body="Average loss across historical days at or beyond the 99% VaR cutoff. Captures tail severity better than VaR alone."
            />
            <span className="num font-semibold text-[var(--navy)]">
              {fmtPct(headline.es99Historical, 2)} ({fmtInr(headline.es99HistoricalInr)})
            </span>
          </div>
          <div className="inline-flex items-center gap-1.5">
            <span className="text-[var(--muted)]">Sharpe</span>
            <span className="num font-semibold text-[var(--navy)]">{fmtRatio(headline.sharpe)}</span>
          </div>
          <div className="inline-flex items-center gap-1.5">
            <span className="text-[var(--muted)]">Sortino</span>
            <span className="num font-semibold text-[var(--navy)]">{fmtRatio(headline.sortino)}</span>
          </div>
          <div className="inline-flex items-center gap-1.5">
            <span className="text-[var(--muted)]">Calmar</span>
            <span className="num font-semibold text-[var(--navy)]">{fmtRatio(headline.calmar)}</span>
          </div>
          <div className="inline-flex items-center gap-1.5">
            <span className="text-[var(--muted)]">Top risk driver</span>
            <span className="font-semibold text-[var(--navy)]">{headline.largestRiskContributor}</span>
            <span className="num text-[var(--muted)]">({fmtPct(headline.largestRiskShare, 1)})</span>
          </div>
          <div className="inline-flex items-center gap-1.5 ml-auto">
            <span className="text-[var(--muted)]">Concentration</span>
            <MetricHelp
              title="Herfindahl-Hirschman Index (HHI)"
              body="Sum of squared portfolio weights (0 to 1). Effective N = 1 / HHI indicates how many equally weighted holdings correspond to this concentration."
            />
            <span className={`num font-semibold ${concStyle}`}>
              HHI {concentration.hhiWeight.toFixed(2)} · {concentration.label}
            </span>
          </div>
        </div>
      </div>

      {/* Section C: Main Analytics Grid (Performance Chart prominent + Adaptive Allocation) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="card p-5 xl:col-span-8 flex flex-col">
          <div className="panel-header">
            <div>
              <h2 className="text-[14px] font-semibold text-[var(--navy)]">
                Historical Portfolio Performance (Growth of ₹100)
              </h2>
              <p className="text-[12px] text-[var(--muted)] mt-0.5">
                {fmtDate(meta.firstDate)} – {fmtDate(meta.dataThrough)} · Daily rebalanced · Dividends reinvested · Zero transaction costs
              </p>
            </div>
            <button
              type="button"
              onClick={() => onOpenTab("performance")}
              className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[var(--accent)] hover:underline cursor-pointer shrink-0"
            >
              Detailed analysis
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="h-[300px] mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={preview} margin={{ top: 8, right: 14, left: 0, bottom: 2 }}>
                <CartesianGrid stroke={CHART_GRID} vertical={false} />
                <XAxis
                  dataKey="date"
                  tickFormatter={shortDateAxis}
                  minTickGap={48}
                  tick={{ fontSize: 11, fill: CHART_AXIS }}
                  axisLine={{ stroke: CHART_GRID }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: CHART_AXIS }}
                  width={48}
                  axisLine={false}
                  tickLine={false}
                />
                <ReferenceLine y={100} stroke="#b8c4d4" strokeDasharray="4 4" />
                <Tooltip
                  content={
                    <ChartTooltip
                      valueFormatter={(v) => `₹${v.toFixed(1)}`}
                    />
                  }
                />
                <Line
                  type="monotone"
                  dataKey="Portfolio"
                  name="Portfolio (₹100 base)"
                  stroke="#14233d"
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 3.5, fill: "#2468b8", stroke: "#fff", strokeWidth: 1.5 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="mt-2.5 text-[11px] text-[var(--muted)] border-t border-[#edf1f5] pt-2.5 leading-relaxed">
            <strong>Model disclosure:</strong> Past back-tested growth does not forecast future returns. 99% VaR ({fmtInr(headline.var99HistoricalInr)}) is an estimated threshold — <em>not</em> the maximum possible loss.
          </p>
        </div>

        {/* Adaptive Allocation: Donut for <=8 holdings, Horizontal Exposure Bars for >8 holdings */}
        <div className="card p-5 xl:col-span-4 flex flex-col">
          <div className="panel-header">
            <div>
              <h2 className="text-[14px] font-semibold text-[var(--navy)]">Allocation Composition</h2>
              <p className="text-[12px] text-[var(--muted)] mt-0.5">
                {useBars ? `Top 10 of ${holdings.length} holdings by weight` : `${holdings.length} holding${holdings.length === 1 ? "" : "s"} · ${fmtInr(meta.portfolioValueInr)}`}
              </p>
            </div>
            <span className="num text-[11px] text-[var(--muted)]">
              Eff. N {concentration.effectiveNWeight?.toFixed(1) ?? "—"}
            </span>
          </div>

          {!useBars ? (
            <>
              <div className="h-[195px] mt-2">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={allocItems}
                      dataKey="weightPct"
                      nameKey="name"
                      innerRadius={56}
                      outerRadius={82}
                      paddingAngle={1.2}
                      stroke="#ffffff"
                      strokeWidth={1.5}
                    >
                      {allocItems.map((entry) => (
                        <Cell key={entry.symbol} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip
                      content={
                        <ChartTooltip
                          labelIsDate={false}
                          valueFormatter={(v) => `${v.toFixed(2)}%`}
                        />
                      }
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-2 divide-y divide-[#edf1f5] text-[12px]">
                {allocItems.map((item) => (
                  <div key={item.symbol} className="flex items-center justify-between gap-2 py-1.5">
                    <span className="inline-flex items-center gap-2 min-w-0">
                      <span
                        className="h-2.5 w-2.5 rounded-[2px] shrink-0"
                        style={{ backgroundColor: item.color }}
                      />
                      <span className="truncate font-medium text-[var(--text)]">{item.symbol}</span>
                    </span>
                    <span className="num text-[var(--text-secondary)] shrink-0">
                      {item.weightPct.toFixed(1)}%
                    </span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="mt-4 space-y-2.5 flex-1">
              {allocItems.map((item) => (
                <div key={item.symbol} className="space-y-1">
                  <div className="flex items-center justify-between text-[11.5px]">
                    <span className="font-medium text-[var(--text)] truncate pr-2">
                      {item.symbol === "Others" ? item.name : item.symbol}
                    </span>
                    <span className="num text-[var(--text-secondary)] shrink-0">
                      {item.weightPct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="h-2 w-full rounded-[2px] bg-[#edf1f5] overflow-hidden">
                    <div
                      className="h-full rounded-[2px]"
                      style={{
                        width: `${Math.min(100, item.weightPct)}%`,
                        backgroundColor: item.color,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Section D: Risk Contribution Contrast + Key Risk Insights */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="card p-5 xl:col-span-7">
          <div className="panel-header">
            <div>
              <h2 className="text-[14px] font-semibold text-[var(--navy)] inline-flex items-center gap-1.5">
                Capital Weight vs. Volatility Risk Share
                <MetricHelp
                  title="Risk Contribution"
                  body="The proportion of total portfolio volatility attributable to each holding using Euler decomposition. Sums exactly to 100%."
                />
              </h2>
              <p className="text-[12px] text-[var(--muted)] mt-0.5">
                Identifies positions contributing disproportionately more (or less) risk than their capital allocation
              </p>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-[var(--muted)] shrink-0">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-3 rounded-[1px] bg-[#b8c4d4]" />
                Capital
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-3 rounded-[1px] bg-[#2468b8]" />
                Risk share
              </span>
            </div>
          </div>

          <div className="mt-4 space-y-3">
            {riskBars.map((row) => {
              const capPct = row.weight * 100;
              const riskPct = row.shareOfRisk * 100;
              const delta = riskPct - capPct;
              return (
                <div key={row.ticker} className="grid grid-cols-[110px_1fr_68px] sm:grid-cols-[130px_1fr_92px] items-center gap-3 text-xs">
                  <div className="min-w-0">
                    <div className="num text-[11.5px] font-medium text-[var(--navy)] truncate">
                      {row.ticker.replace(".NS", "")}
                    </div>
                    <div className="text-[10.5px] text-[var(--muted)] truncate">{row.name}</div>
                  </div>
                  <div className="space-y-1">
                    <div className="h-2 w-full bg-[#edf1f5] rounded-[2px] overflow-hidden">
                      <div
                        className="h-full bg-[#b8c4d4] rounded-[2px]"
                        style={{ width: `${Math.max(1, (capPct / maxBarPct) * 100)}%` }}
                      />
                    </div>
                    <div className="h-2 w-full bg-[#edf1f5] rounded-[2px] overflow-hidden">
                      <div
                        className="h-full bg-[#2468b8] rounded-[2px]"
                        style={{ width: `${Math.max(1, (riskPct / maxBarPct) * 100)}%` }}
                      />
                    </div>
                  </div>
                  <div className="text-right num leading-tight">
                    <div className="text-[11.5px] font-semibold text-[var(--navy)]">{riskPct.toFixed(1)}%</div>
                    <div className="text-[10.5px] text-[var(--muted)]">
                      {delta >= 0 ? `+${delta.toFixed(1)}` : delta.toFixed(1)} pp
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="card p-5 xl:col-span-5 flex flex-col justify-between">
          <div>
            <div className="panel-header">
              <h2 className="text-[14px] font-semibold text-[var(--navy)]">Key Risk Insights</h2>
              <span className="text-[10.5px] text-[var(--muted)]">Computed from data</span>
            </div>
            <ul className="mt-4 divide-y divide-[#edf1f5]">
              {finalInsights.map((line, i) => (
                <li key={line} className="py-3 first:pt-0 last:pb-0 flex items-start gap-3 text-[12.5px] leading-relaxed text-[var(--text-secondary)]">
                  <span className="num text-[11px] font-semibold text-[var(--accent)] mt-0.5 shrink-0">
                    0{i + 1}
                  </span>
                  <span>{line}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="mt-4 pt-3 border-t border-[#edf1f5] flex flex-wrap items-center justify-between gap-2 text-[11.5px]">
            <button
              type="button"
              onClick={() => onOpenTab("var-es")}
              className="text-[var(--accent)] font-medium hover:underline cursor-pointer"
            >
              Inspect 4 VaR/ES models →
            </button>
            <button
              type="button"
              onClick={() => onOpenTab("stress")}
              className="text-[var(--text-secondary)] font-medium hover:text-[var(--navy)] hover:underline cursor-pointer"
            >
              Run stress tests →
            </button>
          </div>
        </div>
      </div>

      {/* Section E: Searchable, inline-editable Holdings Table */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[14px] font-semibold text-[var(--navy)]">
              Active Portfolio Holdings ({holdings.length})
            </h2>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Edit {mode === "amount" ? "₹ amounts" : "weights"} inline and click <strong>Apply Portfolio</strong> to recalculate.
            </p>
          </div>
          <div className="relative w-full sm:w-60">
            <Search className="w-3.5 h-3.5 text-[var(--muted)] absolute left-2.5 top-2 pointer-events-none" />
            <input
              type="text"
              value={tableQuery}
              onChange={(e) => setTableQuery(e.target.value)}
              placeholder="Filter symbol, name, class…"
              className="w-full rounded-[5px] border border-[var(--border)] bg-white pl-8 pr-3 py-1.5 text-xs focus:border-[var(--accent)] focus:outline-none"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>Security</th>
                <th>Asset class</th>
                <th className="text-right">Amount invested</th>
                <th className="text-right">Allocation %</th>
                <th className="text-right">Risk share %</th>
                <th className="text-center w-16">Remove</th>
              </tr>
            </thead>
            <tbody>
              {visibleRows.map((h) => {
                const inDraft = mode === "amount" ? h.ticker in draftAmounts : h.ticker in draftWeights;
                return (
                  <tr key={h.ticker}>
                    <td>
                      <div className="font-medium text-[var(--navy)]">{h.name}</div>
                      <div className="num text-[10.5px] text-[var(--muted)]">{h.symbol}</div>
                    </td>
                    <td className="text-[var(--text-secondary)] whitespace-nowrap">{h.assetClass}</td>
                    <td className="text-right num whitespace-nowrap">
                      {mode === "amount" && inDraft ? (
                        <input
                          type="number"
                          min={0}
                          step={500}
                          aria-label={`Table amount for ${h.symbol}`}
                          value={Number.isFinite(draftAmounts[h.ticker]) ? draftAmounts[h.ticker] : ""}
                          onChange={(e) => onChangeAmount(h.ticker, e.target.value === "" ? NaN : Number(e.target.value))}
                          className="num w-28 rounded-[4px] border border-[var(--border-strong)] bg-white px-2.5 py-1 text-right text-xs focus:border-[var(--accent)] focus:outline-none"
                        />
                      ) : (
                        fmtInr(h.amountInr)
                      )}
                    </td>
                    <td className="text-right num whitespace-nowrap">
                      {mode === "percent" && inDraft ? (
                        <input
                          type="number"
                          min={0}
                          max={100}
                          step={0.5}
                          aria-label={`Table allocation for ${h.symbol}`}
                          value={Number.isFinite(draftWeights[h.ticker]) ? draftWeights[h.ticker] : ""}
                          onChange={(e) => onChangeWeight(h.ticker, e.target.value === "" ? NaN : Number(e.target.value))}
                          className="num w-20 rounded-[4px] border border-[var(--border-strong)] bg-white px-2.5 py-1 text-right text-xs focus:border-[var(--accent)] focus:outline-none"
                        />
                      ) : (
                        fmtPct(h.weight, 2)
                      )}
                    </td>
                    <td className="text-right num font-semibold text-[var(--navy)] whitespace-nowrap">
                      {fmtPct(h.shareOfRisk, 2)}
                    </td>
                    <td className="text-center">
                      <button
                        type="button"
                        disabled={!canRemove || !inDraft}
                        onClick={() => onRemoveTicker(h.ticker)}
                        aria-label={`Remove ${h.symbol}`}
                        title={`Remove ${h.symbol}`}
                        className="inline-flex items-center justify-center rounded p-1 text-[var(--muted)] hover:bg-[var(--bad-soft)] hover:text-[var(--bad)] disabled:opacity-25 disabled:hover:bg-transparent cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="font-semibold text-[var(--navy)]">
                <td colSpan={2}>Total (active applied portfolio)</td>
                <td className="text-right num whitespace-nowrap">{fmtInr(meta.portfolioValueInr)}</td>
                <td className="text-right num whitespace-nowrap">100.00%</td>
                <td className="text-right num whitespace-nowrap">100.00%</td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>

        {filteredHoldings.length > PAGE_SIZE && (
          <div className="px-5 py-3 border-t border-[var(--border)] flex items-center justify-between text-xs text-[var(--muted)]">
            <span>
              Showing {visibleRows.length} of {filteredHoldings.length} holdings
            </span>
            <button
              type="button"
              onClick={() => setShowAllRows((s) => !s)}
              className="font-medium text-[var(--accent)] hover:underline cursor-pointer"
            >
              {showAllRows ? `Show top ${PAGE_SIZE}` : `Show all ${filteredHoldings.length} holdings`}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
