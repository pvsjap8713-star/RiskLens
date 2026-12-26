"use client";

import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, AreaChart, Area, XAxis, YAxis, CartesianGrid } from "recharts";
import type { PortfolioPayload } from "@/lib/types";
import { ASSET_COLORS, fmtDate, fmtInr, fmtPct, fmtRatio, shortDateAxis } from "@/lib/format";

interface OverviewTabProps {
  data: PortfolioPayload;
}

export function OverviewTab({ data }: OverviewTabProps) {
  const { headline, holdings, meta, wealthSeries } = data;
  const donut = holdings.map((h, i) => ({
    name: h.name,
    value: Number((h.weight * 100).toFixed(2)),
    color: ASSET_COLORS[i % ASSET_COLORS.length],
  }));

  // Sample every ~4th point for snappy overview sparkline
  const preview = wealthSeries.filter((_, i) => i % 4 === 0 || i === wealthSeries.length - 1);

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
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
            Total {fmtPct(headline.totalReturn, 1)} · {meta.tradingDays.toLocaleString("en-IN")} trading days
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
            Sharpe {fmtRatio(headline.sharpe)} · Sortino {fmtRatio(headline.sortino)} (rf {(meta.riskFreeRate * 100).toFixed(2)}%)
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
            {headline.drawdownRecovery ? ` (rec. ${fmtDate(headline.drawdownRecovery)})` : " (unrecovered)"}
          </div>
        </div>

        <div className="card kpi-card border-l-4 border-l-[#1b64be]">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              Next-day 99% VaR (252d)
            </span>
            <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-medium text-[#1b64be]">
              Model estimate
            </span>
          </div>
          <div className="text-2xl font-bold text-[#1b64be] tabular">{fmtPct(headline.var99Historical, 2)}</div>
          <div className="text-[11.5px] text-[var(--muted)]">
            Historical: {fmtInr(headline.var99HistoricalInr)} · FHS: {fmtPct(headline.var99Fhs, 2)}
          </div>
        </div>

        <div className="card kpi-card border-l-4 border-l-[#6a4ce2]">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              Next-day 99% ES (252d)
            </span>
            <span className="rounded-full bg-violet-50 px-2 py-0.5 text-[10px] font-medium text-[#6a4ce2]">
              Model estimate
            </span>
          </div>
          <div className="text-2xl font-bold text-[#6a4ce2] tabular">{fmtPct(headline.es99Historical, 2)}</div>
          <div className="text-[11.5px] text-[var(--muted)]">
            Historical: {fmtInr(headline.es99HistoricalInr)} · FHS: {fmtPct(headline.es99Fhs, 2)}
          </div>
        </div>

        <div className="card kpi-card">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[var(--muted)]">
              Largest risk contributor
            </span>
            <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800">
              Volatility share
            </span>
          </div>
          <div className="text-2xl font-bold text-[#10203c] truncate">{headline.largestRiskContributor}</div>
          <div className="text-[11.5px] text-[var(--muted)]">
            {fmtPct(headline.largestRiskShare, 1)} of total portfolio volatility · Calmar {fmtRatio(headline.calmar)}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="card p-5 xl:col-span-5 flex flex-col">
          <h3 className="text-sm font-semibold text-[#10203c]">Portfolio Composition</h3>
          <p className="text-xs text-[var(--muted)] mt-0.5">
            Long-only, daily-rebalanced weights on a hypothetical {fmtInr(meta.portfolioValueInr)} portfolio
          </p>
          <div className="h-[220px] mt-2">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={donut} dataKey="value" nameKey="name" innerRadius={56} outerRadius={86} paddingAngle={2}>
                  {donut.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip formatter={(val: number) => [`${val.toFixed(2)}%`, "Weight"]} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <table className="data-table mt-2">
            <thead>
              <tr>
                <th>Asset</th>
                <th>Class</th>
                <th className="text-right">Weight</th>
                <th className="text-right">Value</th>
              </tr>
            </thead>
            <tbody>
              {holdings.map((h, i) => (
                <tr key={h.ticker}>
                  <td className="font-medium text-slate-900">
                    <span
                      className="inline-block w-2.5 h-2.5 rounded-sm mr-2 align-middle"
                      style={{ background: ASSET_COLORS[i % ASSET_COLORS.length] }}
                    />
                    {h.name}
                  </td>
                  <td className="text-[var(--muted)]">{h.assetClass}</td>
                  <td className="text-right whitespace-nowrap">{fmtPct(h.weight, 2)}</td>
                  <td className="text-right whitespace-nowrap">{fmtInr(h.weight * meta.portfolioValueInr)}</td>
                </tr>
              ))}
            </tbody>
          </table>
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
          <div className="h-[320px] mt-4">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={preview} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="ovGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#1b64be" stopOpacity={0.22} />
                    <stop offset="95%" stopColor="#1b64be" stopOpacity={0.01} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                <XAxis
                  dataKey="date"
                  tickFormatter={shortDateAxis}
                  minTickGap={42}
                  tick={{ fontSize: 11, fill: "#5a6b84" }}
                />
                <YAxis tick={{ fontSize: 11, fill: "#5a6b84" }} width={48} />
                <Tooltip
                  labelFormatter={(l) => fmtDate(String(l))}
                  formatter={(v: number) => [`INR ${v.toFixed(1)}`, "Portfolio"]}
                />
                <Area type="monotone" dataKey="Portfolio" stroke="#1b64be" strokeWidth={2} fill="url(#ovGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-4 rounded-lg bg-blue-50/70 border border-blue-200/70 px-3.5 py-2.5 text-xs text-slate-700 leading-relaxed">
            <strong>How to read VaR:</strong> A 99% one-day VaR is <em>not</em> the worst possible loss. It is an estimated
            threshold expected to be exceeded about 1% of trading days if the model is calibrated. Look at{" "}
            <strong>Backtesting</strong> to check whether past losses matched each model&apos;s promise.
          </div>
        </div>
      </div>
    </div>
  );
}
