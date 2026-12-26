"use client";

import { useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Search } from "lucide-react";
import type { PortfolioPayload } from "@/lib/types";
import {
  ASSET_COLORS,
  CHART_AXIS,
  CHART_GRID,
  directionMark,
  fmtDate,
  fmtPct,
  fmtRatio,
  shortDateAxis,
} from "@/lib/format";
import { ChartTooltip } from "./ui/ChartTooltip";
import { MetricHelp } from "./ui/MetricHelp";

interface PerformanceTabProps {
  data: PortfolioPayload;
  onRefetchWithCost: (bps: number) => void;
  costLoading: boolean;
}

function corrColor(val: number): string {
  if (val >= 0.999) return "bg-[#14233d] text-white";
  if (val >= 0.6) return "bg-[#2468b8]/85 text-white";
  if (val >= 0.35) return "bg-[#2468b8]/32 text-[#14233d]";
  if (val >= 0.1) return "bg-[#2468b8]/14 text-[#14233d]";
  if (val > -0.1) return "bg-[#f6f7f9] text-[#4a596d]";
  return "bg-[#edf7f4] text-[#16836b]";
}

export function PerformanceTab({ data, onRefetchWithCost, costLoading }: PerformanceTabProps) {
  const {
    performance,
    riskContributions,
    correlation,
    wealthSeries,
    holdings,
    buyAndHoldSummary,
    meta,
    headline,
    benchmark,
    assetClassBreakdown,
    takeaways,
  } = data;
  const [costBps, setCostBps] = useState(meta.costBps);
  const [perfQuery, setPerfQuery] = useState("");
  const series = wealthSeries.filter((_, i) => i % 4 === 0 || i === wealthSeries.length - 1);
  const chartHoldings = meta.topChartTickers?.length
    ? meta.topChartTickers
        .map((t) => holdings.find((h) => h.ticker === t))
        .filter((h): h is NonNullable<typeof h> => Boolean(h))
    : holdings.slice(0, 6);

  const riskCompare = [...riskContributions]
    .sort((a, b) => b.weight - a.weight)
    .slice(0, 12)
    .map((r) => ({
      name: r.name.length > 14 ? r.ticker.replace(".NS", "") : r.name,
      "Capital weight (%)": Number((r.weight * 100).toFixed(2)),
      "Risk share (%)": Number((r.shareOfRisk * 100).toFixed(2)),
    }));

  const filteredPerf = performance.filter((row) => {
    if (!perfQuery.trim() || row.isPortfolio) return true;
    const q = perfQuery.toLowerCase();
    return row.name.toLowerCase().includes(q) || row.ticker.toLowerCase().includes(q);
  });

  return (
    <div className="space-y-5">
      {/* Unified Risk-Adjusted Performance Strip */}
      <div className="card overflow-hidden">
        <div className="grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-[var(--border)]">
          <div className="p-4 sm:p-5">
            <div className="text-[11.5px] font-medium text-[var(--muted)] inline-flex items-center gap-1">
              Sharpe ratio
              <MetricHelp
                title="Sharpe Ratio"
                body="Excess annualised return above the risk-free rate divided by annualised portfolio volatility."
              />
            </div>
            <div className="num text-[22px] font-semibold text-[var(--navy)] mt-1.5">
              {fmtRatio(headline.sharpe)}
            </div>
            <div className="text-[11px] text-[var(--muted)] mt-1 num">
              rf = {(meta.riskFreeRate * 100).toFixed(2)}% p.a.
            </div>
          </div>
          <div className="p-4 sm:p-5">
            <div className="text-[11.5px] font-medium text-[var(--muted)] inline-flex items-center gap-1">
              Sortino ratio
              <MetricHelp
                title="Sortino Ratio"
                body="Excess return divided by downside deviation below the daily risk-free return, penalising only adverse volatility."
              />
            </div>
            <div className="num text-[22px] font-semibold text-[var(--navy)] mt-1.5">
              {fmtRatio(headline.sortino)}
            </div>
            <div className="text-[11px] text-[var(--muted)] mt-1">Downside deviation basis</div>
          </div>
          <div className="p-4 sm:p-5">
            <div className="text-[11.5px] font-medium text-[var(--muted)] inline-flex items-center gap-1">
              Calmar ratio
              <MetricHelp
                title="Calmar Ratio"
                body="Annualised return divided by the absolute magnitude of maximum historical drawdown."
              />
            </div>
            <div className="num text-[22px] font-semibold text-[var(--navy)] mt-1.5">
              {fmtRatio(headline.calmar)}
            </div>
            <div className="text-[11px] text-[var(--muted)] mt-1">Return / |Max drawdown|</div>
          </div>
        </div>
      </div>

      {/* Risk-vs-Capital Takeaways */}
      {takeaways && takeaways.length > 0 && (
        <div className="card p-4 border-l-[3px] border-l-[var(--accent)] bg-[var(--surface)]">
          <h3 className="text-[12px] font-semibold text-[var(--navy)] mb-2">
            Key Risk &amp; Concentration Findings
          </h3>
          <ul className="space-y-1.5 text-[12.5px] text-[var(--text-secondary)] list-disc pl-4 leading-relaxed">
            {takeaways.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Benchmark Comparison (NIFTYBEES ETF proxy) & Asset-Class Concentration */}
      {(benchmark || (assetClassBreakdown && assetClassBreakdown.length > 0)) && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
          {benchmark && (
            <div className="card p-5 xl:col-span-7">
              <div className="panel-header">
                <div>
                  <h3 className="text-[14px] font-semibold text-[var(--navy)]">
                    Benchmark Comparison — {benchmark.label}
                  </h3>
                  <p className="text-[11.5px] text-[var(--muted)] mt-0.5">{benchmark.disclaimer}</p>
                </div>
                <span className="tag bg-[var(--surface-tint)] text-[var(--text-secondary)] border border-[var(--border)] num">
                  {benchmark.matchedDays.toLocaleString("en-IN")} days
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-px bg-[var(--border)] border border-[var(--border)] rounded-[6px] overflow-hidden mt-3.5 text-xs">
                <div className="bg-[var(--surface-subtle)] p-3">
                  <div className="text-[10.5px] text-[var(--muted)] inline-flex items-center gap-1">
                    Beta
                    <MetricHelp
                      title="Portfolio Beta"
                      body="Sensitivity of daily portfolio returns to movements in the NIFTYBEES ETF proxy."
                    />
                  </div>
                  <div className="num text-[17px] font-semibold text-[var(--navy)] mt-0.5">
                    {fmtRatio(benchmark.beta)}
                  </div>
                </div>
                <div className="bg-[var(--surface-subtle)] p-3">
                  <div className="text-[10.5px] text-[var(--muted)] inline-flex items-center gap-1">
                    Tracking error
                    <MetricHelp
                      title="Tracking Error"
                      body="Annualised standard deviation of daily return differences versus the benchmark proxy."
                    />
                  </div>
                  <div className="num text-[17px] font-semibold text-[var(--navy)] mt-0.5">
                    {fmtPct(benchmark.trackingError, 1)}
                  </div>
                </div>
                <div className="bg-[var(--surface-subtle)] p-3">
                  <div className="text-[10.5px] text-[var(--muted)]">Excess return</div>
                  <div
                    className={`num text-[17px] font-semibold mt-0.5 ${
                      (benchmark.activeReturnAnn ?? 0) >= 0 ? "text-[var(--good)]" : "text-[var(--bad)]"
                    }`}
                  >
                    <span className="text-[11px] mr-0.5">{directionMark(benchmark.activeReturnAnn)}</span>
                    {fmtPct(benchmark.activeReturnAnn, 1, true)}
                  </div>
                </div>
                <div className="bg-[var(--surface-subtle)] p-3">
                  <div className="text-[10.5px] text-[var(--muted)] inline-flex items-center gap-1">
                    Info ratio
                    <MetricHelp
                      title="Information Ratio"
                      body="Annualised active return divided by tracking error."
                    />
                  </div>
                  <div className="num text-[17px] font-semibold text-[var(--navy)] mt-0.5">
                    {fmtRatio(benchmark.informationRatio)}
                  </div>
                </div>
              </div>
              <div className="h-[225px] mt-4">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={benchmark.series} margin={{ top: 6, right: 10, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke={CHART_GRID} vertical={false} />
                    <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={44} tick={{ fontSize: 10.5, fill: CHART_AXIS }} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
                    <YAxis tick={{ fontSize: 10.5, fill: CHART_AXIS }} width={46} axisLine={false} tickLine={false} />
                    <ReferenceLine y={100} stroke="#cbd5e1" strokeDasharray="3 3" />
                    <Tooltip content={<ChartTooltip valueFormatter={(v) => `₹${v.toFixed(1)}`} />} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="portfolio" name="Portfolio" stroke="#14233d" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="benchmark" name="NIFTYBEES proxy" stroke="#2468b8" strokeWidth={1.7} strokeDasharray="5 3" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {assetClassBreakdown && assetClassBreakdown.length > 0 && (
            <div className={`card overflow-hidden ${benchmark ? "xl:col-span-5" : "xl:col-span-12"}`}>
              <div className="px-5 py-4 border-b border-[var(--border)]">
                <h3 className="text-[14px] font-semibold text-[var(--navy)]">Asset-Class Exposure</h3>
                <p className="text-[11.5px] text-[var(--muted)] mt-0.5">
                  Top-3 holdings: <strong className="num text-[var(--navy)]">{fmtPct(data.concentration.top3Weight, 1)}</strong> · Verified NSE asset classes
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Asset class</th>
                      <th className="text-right">Count</th>
                      <th className="text-right">Weight</th>
                      <th className="text-right">Risk share</th>
                    </tr>
                  </thead>
                  <tbody>
                    {assetClassBreakdown.map((row) => (
                      <tr key={row.assetClass}>
                        <td className="font-medium text-[var(--navy)]">{row.assetClass}</td>
                        <td className="text-right num">{row.count}</td>
                        <td className="text-right num">{fmtPct(row.weight, 1)}</td>
                        <td className="text-right num font-semibold text-[var(--navy)]">{fmtPct(row.shareOfRisk, 1)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Growth of ₹100 */}
      <div className="card p-5">
        <div className="panel-header">
          <div>
            <h3 className="text-[14px] font-semibold text-[var(--navy)]">Portfolio vs. Individual Holdings (₹100 Base)</h3>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Simple daily returns, daily rebalancing, dividends reinvested
              {holdings.length > chartHoldings.length
                ? ` · Top ${chartHoldings.length} of ${holdings.length} holdings shown`
                : ""}
            </p>
          </div>
        </div>
        <div className="h-[320px] mt-3">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid stroke={CHART_GRID} vertical={false} />
              <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={44} tick={{ fontSize: 11, fill: CHART_AXIS }} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
              <YAxis tick={{ fontSize: 11, fill: CHART_AXIS }} width={50} axisLine={false} tickLine={false} />
              <ReferenceLine y={100} stroke="#cbd5e1" strokeDasharray="3 3" />
              <Tooltip content={<ChartTooltip valueFormatter={(v) => `₹${v.toFixed(1)}`} />} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Line type="monotone" dataKey="Portfolio" stroke="#14233d" strokeWidth={2.3} dot={false} />
              {chartHoldings.map((h, i) => (
                <Line
                  key={h.ticker}
                  type="monotone"
                  dataKey={h.ticker}
                  name={h.symbol}
                  stroke={ASSET_COLORS[(i + 1) % ASSET_COLORS.length]}
                  strokeWidth={1.3}
                  strokeOpacity={0.78}
                  dot={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Drawdown + Risk contribution */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="card p-5">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">Historical Drawdown</h3>
          <p className="text-[12px] text-[var(--muted)] mt-0.5">Percentage decline below prior peak</p>
          <div className="h-[260px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={CHART_GRID} vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={44} tick={{ fontSize: 11, fill: CHART_AXIS }} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
                <YAxis tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} tick={{ fontSize: 11, fill: CHART_AXIS }} width={46} axisLine={false} tickLine={false} />
                <Tooltip content={<ChartTooltip valueFormatter={(v) => fmtPct(v, 2)} />} />
                <Area type="monotone" dataKey="drawdown" name="Drawdown" stroke="#b83b42" fill="#b83b42" fillOpacity={0.14} strokeWidth={1.6} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">Capital Weight vs. Risk Share</h3>
          <p className="text-[12px] text-[var(--muted)] mt-0.5">
            Euler volatility decomposition (exact sum = 100%{riskContributions.length > 12 ? " · top 12 shown" : ""})
          </p>
          <div className="h-[260px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={riskCompare} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={CHART_GRID} vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: CHART_AXIS }} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
                <YAxis tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: CHART_AXIS }} width={42} axisLine={false} tickLine={false} />
                <Tooltip content={<ChartTooltip labelIsDate={false} valueFormatter={(v) => `${v.toFixed(2)}%`} />} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Capital weight (%)" fill="#b8c4d4" radius={[2, 2, 0, 0]} />
                <Bar dataKey="Risk share (%)" fill="#2468b8" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Correlation Heatmap & Rebalancing */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="card p-5 xl:col-span-5 overflow-x-auto">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">Correlation Matrix</h3>
          <p className="text-[12px] text-[var(--muted)] mt-0.5">
            {correlation.labels.length < 2
              ? "Single-asset portfolio — pairwise correlations require at least 2 holdings."
              : correlation.isTruncated
              ? `Top ${correlation.labels.length} of ${correlation.fullCount} holdings (full matrix in ZIP export)`
              : "Full-sample daily return correlation (symmetric, diag = 1.00)"}
          </p>
          {correlation.labels.length >= 2 && (
            <table className="w-full mt-3 text-xs border-separate border-spacing-1">
              <thead>
                <tr>
                  <th />
                  {correlation.labels.map((l) => (
                    <th key={l} className="text-[10px] font-medium text-[var(--muted)] pb-1 px-0.5 text-center">
                      {l.split(" ")[0].slice(0, 6)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {correlation.matrix.map((row, i) => (
                  <tr key={correlation.labels[i]}>
                    <td className="text-[10.5px] font-medium text-[var(--text-secondary)] pr-1.5 whitespace-nowrap">
                      {correlation.labels[i].split(" ")[0].slice(0, 8)}
                    </td>
                    {row.map((val, j) => (
                      <td
                        key={`${i}-${j}`}
                        className={`num text-center py-1.5 px-0.5 rounded-[3px] text-[10.5px] font-medium ${corrColor(val)}`}
                      >
                        {val.toFixed(2)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card overflow-hidden xl:col-span-7">
          <div className="px-5 py-4 border-b border-[var(--border)] flex items-start justify-between gap-3 flex-wrap">
            <div>
              <h3 className="text-[14px] font-semibold text-[var(--navy)]">Daily Rebalancing vs. Buy-and-Hold</h3>
              <p className="text-[12px] text-[var(--muted)] mt-0.5">Effect of resetting weights daily with one-way trading costs</p>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <label htmlFor="cost-bps-slider" className="text-[var(--muted)] whitespace-nowrap">
                Cost: <strong className="num text-[var(--navy)]">{costBps} bps</strong>
              </label>
              <input
                id="cost-bps-slider"
                type="range"
                min={0}
                max={50}
                step={5}
                value={costBps}
                onChange={(e) => setCostBps(Number(e.target.value))}
                className="w-24 accent-[#2468b8]"
              />
              <button
                type="button"
                disabled={costLoading}
                onClick={() => onRefetchWithCost(costBps)}
                className="rounded-[5px] bg-[var(--navy)] text-white px-2.5 py-1 text-[11px] font-medium hover:bg-[var(--navy-muted)] disabled:opacity-50 cursor-pointer"
              >
                {costLoading ? "…" : "Update"}
              </button>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Strategy</th>
                  <th className="text-right">Total</th>
                  <th className="text-right">Ann. ret</th>
                  <th className="text-right">Ann. vol</th>
                  <th className="text-right">Max DD</th>
                  <th className="text-right">Turnover/yr</th>
                </tr>
              </thead>
              <tbody>
                {buyAndHoldSummary.map((row) => (
                  <tr key={String(row.Strategy)}>
                    <td className="font-medium text-[var(--navy)]">{String(row.Strategy)}</td>
                    <td className="text-right num">{fmtPct(Number(row["Total return"]), 1)}</td>
                    <td className="text-right num">{fmtPct(Number(row["Annualised return"]), 1)}</td>
                    <td className="text-right num">{fmtPct(Number(row["Annualised volatility"]), 1)}</td>
                    <td className="text-right num text-[var(--bad)]">{fmtPct(Number(row["Max drawdown"]), 1)}</td>
                    <td className="text-right num">{fmtPct(Number(row["Annual turnover (one-way)"]), 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Full performance table */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">
            Performance &amp; Drawdown Table ({performance.length - 1} holding{performance.length - 1 === 1 ? "" : "s"})
          </h3>
          {performance.length > 10 && (
            <div className="relative w-52">
              <Search className="w-3.5 h-3.5 text-[var(--muted)] absolute left-2.5 top-2 pointer-events-none" />
              <input
                type="text"
                value={perfQuery}
                onChange={(e) => setPerfQuery(e.target.value)}
                placeholder="Filter assets…"
                className="w-full rounded-[5px] border border-[var(--border)] pl-8 pr-3 py-1 text-xs focus:border-[var(--accent)] focus:outline-none"
              />
            </div>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>Asset</th>
                <th className="text-right">Total return</th>
                <th className="text-right">Ann. return</th>
                <th className="text-right">Ann. vol</th>
                <th className="text-right">Max DD</th>
                <th>Peak → Trough</th>
                <th className="text-right">Best day</th>
                <th className="text-right">Worst day</th>
              </tr>
            </thead>
            <tbody>
              {filteredPerf.map((row) => (
                <tr key={row.ticker} className={row.isPortfolio ? "bg-[var(--accent-soft)]/60 font-semibold" : ""}>
                  <td className="text-[var(--navy)]">{row.name}</td>
                  <td className="text-right num">{fmtPct(row.totalReturn, 1)}</td>
                  <td className="text-right num">{fmtPct(row.annualisedReturn, 1)}</td>
                  <td className="text-right num">{fmtPct(row.annualisedVolatility, 1)}</td>
                  <td className="text-right num text-[var(--bad)]">{fmtPct(row.maxDrawdown, 1)}</td>
                  <td className="text-[var(--muted)] whitespace-nowrap">
                    {fmtDate(row.drawdownPeak)} → {fmtDate(row.drawdownTrough)}
                  </td>
                  <td className="text-right num text-[var(--good)]">{fmtPct(row.bestDay, 2, true)}</td>
                  <td className="text-right num text-[var(--bad)]">{fmtPct(row.worstDay, 2, true)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
