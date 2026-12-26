"use client";

import { useState } from "react";
import {
  LineChart,
  Line,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import type { PortfolioPayload } from "@/lib/types";
import { ASSET_COLORS, fmtDate, fmtPct, fmtRatio, shortDateAxis } from "@/lib/format";

interface PerformanceTabProps {
  data: PortfolioPayload;
  onRefetchWithCost: (bps: number) => void;
  costLoading: boolean;
}

function corrColor(val: number): string {
  if (val >= 0.999) return "bg-[#10203c] text-white";
  if (val >= 0.6) return "bg-[#1b64be]/80 text-white";
  if (val >= 0.35) return "bg-[#1b64be]/35 text-[#10203c]";
  if (val >= 0.1) return "bg-[#1b64be]/15 text-[#10203c]";
  if (val > -0.1) return "bg-slate-50 text-slate-700";
  return "bg-emerald-100 text-emerald-900";
}

export function PerformanceTab({ data, onRefetchWithCost, costLoading }: PerformanceTabProps) {
  const { performance, riskContributions, correlation, wealthSeries, holdings, buyAndHoldSummary, meta, headline, benchmark, assetClassBreakdown, takeaways } = data;
  const [costBps, setCostBps] = useState(meta.costBps);
  const [perfQuery, setPerfQuery] = useState("");
  const series = wealthSeries.filter((_, i) => i % 4 === 0 || i === wealthSeries.length - 1);
  const chartHoldings = (meta.topChartTickers?.length
    ? meta.topChartTickers.map((t) => holdings.find((h) => h.ticker === t)).filter((h): h is NonNullable<typeof h> => Boolean(h))
    : holdings.slice(0, 6)
  );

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
      {/* Risk-adjusted KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="card p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">Sharpe ratio</div>
          <div className="text-2xl font-bold text-[#10203c] mt-1 tabular">{fmtRatio(headline.sharpe)}</div>
          <div className="text-[11px] text-[var(--muted)] mt-1">
            Excess return / volatility at rf = {(meta.riskFreeRate * 100).toFixed(2)}% p.a.
          </div>
        </div>
        <div className="card p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">Sortino ratio</div>
          <div className="text-2xl font-bold text-[#10203c] mt-1 tabular">{fmtRatio(headline.sortino)}</div>
          <div className="text-[11px] text-[var(--muted)] mt-1">Uses target downside deviation below daily rf</div>
        </div>
        <div className="card p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">Calmar ratio</div>
          <div className="text-2xl font-bold text-[#10203c] mt-1 tabular">{fmtRatio(headline.calmar)}</div>
          <div className="text-[11px] text-[var(--muted)] mt-1">Annualised return / |maximum drawdown|</div>
        </div>
      </div>

      {/* Risk-vs-Capital Takeaways */}
      {takeaways && takeaways.length > 0 && (
        <div className="card p-4 bg-blue-50/60 border-blue-200/80">
          <h3 className="text-xs font-bold uppercase tracking-wide text-[#10203c] mb-1.5">
            Key Risk &amp; Concentration Takeaways
          </h3>
          <ul className="space-y-1 text-xs text-slate-800 list-disc pl-4 leading-relaxed">
            {takeaways.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Benchmark Comparison (NIFTYBEES ETF proxy) & Asset-Class Concentration */}
      {(benchmark || (assetClassBreakdown && assetClassBreakdown.length > 0)) && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
          {benchmark && (
            <div className="card p-5 xl:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-[#10203c]">Benchmark Comparison — {benchmark.label}</h3>
                  <p className="text-[11px] text-[var(--muted)] mt-0.5">{benchmark.disclaimer}</p>
                </div>
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                  {benchmark.matchedDays.toLocaleString("en-IN")} matched days
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-3 text-xs">
                <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
                  <div className="text-[10px] uppercase text-[var(--muted)]">Beta</div>
                  <div className="text-lg font-bold text-[#10203c] tabular">{fmtRatio(benchmark.beta)}</div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
                  <div className="text-[10px] uppercase text-[var(--muted)]">Tracking error</div>
                  <div className="text-lg font-bold text-[#10203c] tabular">{fmtPct(benchmark.trackingError, 1)}</div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
                  <div className="text-[10px] uppercase text-[var(--muted)]">Excess return</div>
                  <div className={`text-lg font-bold tabular ${(benchmark.activeReturnAnn ?? 0) >= 0 ? "text-emerald-700" : "text-red-700"}`}>
                    {fmtPct(benchmark.activeReturnAnn, 1, true)}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
                  <div className="text-[10px] uppercase text-[var(--muted)]">Info ratio</div>
                  <div className="text-lg font-bold text-[#10203c] tabular">{fmtRatio(benchmark.informationRatio)}</div>
                </div>
              </div>
              <div className="h-[220px] mt-3">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={benchmark.series} margin={{ top: 6, right: 10, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                    <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={42} tick={{ fontSize: 10.5, fill: "#5a6b84" }} />
                    <YAxis tick={{ fontSize: 10.5, fill: "#5a6b84" }} width={46} />
                    <Tooltip labelFormatter={(l) => fmtDate(String(l))} formatter={(v: number) => `INR ${v.toFixed(1)}`} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="portfolio" name="Portfolio" stroke="#10203c" strokeWidth={2.2} dot={false} />
                    <Line type="monotone" dataKey="benchmark" name="NIFTYBEES proxy" stroke="#1b64be" strokeWidth={1.8} strokeDasharray="5 3" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {assetClassBreakdown && assetClassBreakdown.length > 0 && (
            <div className={`card p-5 overflow-x-auto ${benchmark ? "xl:col-span-5" : "xl:col-span-12"}`}>
              <h3 className="text-sm font-semibold text-[#10203c]">Asset-Class Concentration</h3>
              <p className="text-[11px] text-[var(--muted)] mt-0.5">
                Top-3 holdings: <strong>{fmtPct(data.concentration.top3Weight, 1)}</strong> · Grouped by verified NSE class (no estimated sectors)
              </p>
              <table className="data-table mt-3">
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
                      <td className="font-medium text-slate-900">{row.assetClass}</td>
                      <td className="text-right">{row.count}</td>
                      <td className="text-right">{fmtPct(row.weight, 1)}</td>
                      <td className="text-right font-semibold">{fmtPct(row.shareOfRisk, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Growth of INR 100 */}
      <div className="card p-5">
        <h3 className="text-sm font-semibold text-[#10203c]">Portfolio vs. Individual Assets (INR 100 Invested)</h3>
        <p className="text-xs text-[var(--muted)] mt-0.5">
          Historical simple returns, daily rebalancing, dividends reinvested
          {holdings.length > chartHoldings.length ? ` · Showing top ${chartHoldings.length} of ${holdings.length} holdings by weight` : ""}
        </p>
        <div className="h-[320px] mt-3">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
              <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={42} tick={{ fontSize: 11, fill: "#5a6b84" }} />
              <YAxis tick={{ fontSize: 11, fill: "#5a6b84" }} width={50} />
              <Tooltip labelFormatter={(l) => fmtDate(String(l))} formatter={(v: number) => `INR ${v.toFixed(1)}`} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Line type="monotone" dataKey="Portfolio" stroke="#10203c" strokeWidth={2.6} dot={false} />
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
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-[#10203c]">Portfolio Drawdown</h3>
          <p className="text-xs text-[var(--muted)] mt-0.5">Percentage drop below prior all-time peak</p>
          <div className="h-[260px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={42} tick={{ fontSize: 11, fill: "#5a6b84" }} />
                <YAxis tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} tick={{ fontSize: 11, fill: "#5a6b84" }} width={46} />
                <Tooltip
                  labelFormatter={(l) => fmtDate(String(l))}
                  formatter={(v: number) => [fmtPct(v, 2), "Drawdown"]}
                />
                <Area type="monotone" dataKey="drawdown" stroke="#b91c1c" fill="#fecaca" fillOpacity={0.65} strokeWidth={1.7} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <h3 className="text-sm font-semibold text-[#10203c]">Capital Weight vs. Share of Portfolio Risk</h3>
          <p className="text-xs text-[var(--muted)] mt-0.5">
            Euler volatility decomposition (exact sum = 100%{riskContributions.length > 12 ? " · top 12 shown" : ""})
          </p>
          <div className="h-[260px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={riskCompare} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#5a6b84" }} />
                <YAxis tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: "#5a6b84" }} width={42} />
                <Tooltip formatter={(v: number) => `${v.toFixed(2)}%`} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Capital weight (%)" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Risk share (%)" fill="#1b64be" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Correlation Heatmap & Rebalancing */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        <div className="card p-5 xl:col-span-5 overflow-x-auto">
          <h3 className="text-sm font-semibold text-[#10203c]">Correlation Matrix</h3>
          <p className="text-xs text-[var(--muted)] mt-0.5">
            {correlation.labels.length < 2
              ? "Single-asset portfolio — pairwise correlations require at least 2 assets."
              : correlation.isTruncated
              ? `Top ${correlation.labels.length} of ${correlation.fullCount} holdings by weight (full matrix in ZIP export)`
              : "Full-sample daily return correlation (symmetric, diag = 1.00)"}
          </p>
          {correlation.labels.length >= 2 && (
            <table className="w-full mt-3 text-xs border-separate border-spacing-1">
              <thead>
                <tr>
                  <th />
                  {correlation.labels.map((l) => (
                    <th key={l} className="text-[10px] font-semibold text-[var(--muted)] pb-1 px-0.5 text-center">
                      {l.split(" ")[0].slice(0, 6)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {correlation.matrix.map((row, i) => (
                  <tr key={correlation.labels[i]}>
                    <td className="text-[10.5px] font-medium text-slate-700 pr-1.5 whitespace-nowrap">
                      {correlation.labels[i].split(" ")[0].slice(0, 8)}
                    </td>
                    {row.map((val, j) => (
                      <td
                        key={`${i}-${j}`}
                        className={`text-center py-1.5 px-0.5 rounded text-[10.5px] font-semibold tabular ${corrColor(val)}`}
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

        <div className="card p-5 xl:col-span-7">
          <div className="flex items-start justify-between gap-3 flex-wrap">
            <div>
              <h3 className="text-sm font-semibold text-[#10203c]">Daily Rebalancing vs. Buy-and-Hold</h3>
              <p className="text-xs text-[var(--muted)] mt-0.5">Impact of resetting weights daily with one-way trading costs</p>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <label className="text-[var(--muted)] whitespace-nowrap">Cost: <strong>{costBps} bps</strong></label>
              <input
                type="range"
                min={0}
                max={50}
                step={5}
                value={costBps}
                onChange={(e) => setCostBps(Number(e.target.value))}
                className="w-24 accent-[#1b64be]"
              />
              <button
                type="button"
                disabled={costLoading}
                onClick={() => onRefetchWithCost(costBps)}
                className="rounded bg-[#10203c] text-white px-2.5 py-1 text-[11px] font-medium hover:bg-[#1b3158] disabled:opacity-50"
              >
                {costLoading ? "..." : "Update"}
              </button>
            </div>
          </div>
          <div className="overflow-x-auto mt-3">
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
                    <td className="font-medium text-slate-900">{String(row.Strategy)}</td>
                    <td className="text-right">{fmtPct(Number(row["Total return"]), 1)}</td>
                    <td className="text-right">{fmtPct(Number(row["Annualised return"]), 1)}</td>
                    <td className="text-right">{fmtPct(Number(row["Annualised volatility"]), 1)}</td>
                    <td className="text-right text-red-700">{fmtPct(Number(row["Max drawdown"]), 1)}</td>
                    <td className="text-right">{fmtPct(Number(row["Annual turnover (one-way)"]), 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Full performance table */}
      <div className="card p-5 overflow-x-auto">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[#10203c]">
            Performance &amp; Drawdown Table ({performance.length - 1} holding{performance.length - 1 === 1 ? "" : "s"})
          </h3>
          {performance.length > 12 && (
            <input
              type="text"
              value={perfQuery}
              onChange={(e) => setPerfQuery(e.target.value)}
              placeholder="Filter assets..."
              className="rounded-md border border-[var(--border)] px-3 py-1 text-xs w-52"
            />
          )}
        </div>
        <table className="data-table mt-3">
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
              <tr key={row.ticker} className={row.isPortfolio ? "bg-blue-50/50 font-semibold" : ""}>
                <td className="text-slate-900">{row.name}</td>
                <td className="text-right">{fmtPct(row.totalReturn, 1)}</td>
                <td className="text-right">{fmtPct(row.annualisedReturn, 1)}</td>
                <td className="text-right">{fmtPct(row.annualisedVolatility, 1)}</td>
                <td className="text-right text-red-700">{fmtPct(row.maxDrawdown, 1)}</td>
                <td className="text-[var(--muted)] whitespace-nowrap">
                  {fmtDate(row.drawdownPeak)} → {fmtDate(row.drawdownTrough)}
                </td>
                <td className="text-right text-emerald-700">{fmtPct(row.bestDay, 2, true)}</td>
                <td className="text-right text-red-700">{fmtPct(row.worstDay, 2, true)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
