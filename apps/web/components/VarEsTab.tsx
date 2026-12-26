"use client";

import { useState } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { PortfolioPayload } from "@/lib/types";
import { CHART_AXIS, CHART_GRID, MODEL_COLORS, MODEL_DASH, fmtInr, fmtPct, shortDateAxis } from "@/lib/format";
import { ChartTooltip } from "./ui/ChartTooltip";
import { MetricHelp } from "./ui/MetricHelp";

interface VarEsTabProps {
  data: PortfolioPayload;
}

const MODEL_NOTES: Record<string, string> = {
  Historical: "Empirical quantile (PERCENTILE.INC); captures fat tails, slow to react.",
  Normal: "Equal-weight σ with Gaussian tails; often understates extreme losses.",
  EWMA: "Decay-weighted σ (λ = 0.94) with Gaussian tails; reacts fast, thin tails.",
  FHS: "Causal EWMA volatility scaling + empirical shocks (Hull & White, 1998).",
};

export function VarEsTab({ data }: VarEsTabProps) {
  const { risk, meta } = data;
  const [confidence, setConfidence] = useState<number>(meta.confidenceLevels[0] ?? 0.99);
  const [windowDays, setWindowDays] = useState<number>(meta.windows[0] ?? 252);

  const selectedLatest = risk.latest.filter(
    (r) => r.window === windowDays && Math.abs(r.confidence - confidence) < 1e-6,
  );
  const rollingKey = `${windowDays}_${Math.round(confidence * 100)}`;
  const rawRolling = risk.rolling[rollingKey] ?? [];
  const rolling = rawRolling.filter((_, i) => i % 3 === 0 || i === rawRolling.length - 1);

  return (
    <div className="space-y-5">
      {/* Controls & Unified Model Strip */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[14px] font-semibold text-[var(--navy)] inline-flex items-center gap-1.5">
              One-Day-Ahead Value at Risk &amp; Expected Shortfall
              <MetricHelp
                title="Loss Magnitude Convention"
                body="All VaR and ES estimates are shown as positive one-day potential loss magnitudes. Forecasts for day t strictly use returns through day t − 1."
              />
            </h2>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              EWMA λ = {meta.ewmaLambda} · Base portfolio value <span className="num">{fmtInr(meta.portfolioValueInr)}</span> · Causal rolling estimation
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div role="group" aria-label="Confidence level" className="inline-flex rounded-[5px] border border-[var(--border)] p-0.5 bg-[var(--surface-subtle)]">
              {meta.confidenceLevels.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setConfidence(c)}
                  className={`num px-3 py-1 rounded-[4px] text-xs font-medium transition cursor-pointer ${
                    Math.abs(confidence - c) < 1e-6
                      ? "bg-[var(--navy)] text-white"
                      : "text-[var(--text-secondary)] hover:text-[var(--navy)]"
                  }`}
                >
                  {Math.round(c * 100)}%
                </button>
              ))}
            </div>
            <div role="group" aria-label="Lookback window" className="inline-flex rounded-[5px] border border-[var(--border)] p-0.5 bg-[var(--surface-subtle)]">
              {meta.windows.map((w) => (
                <button
                  key={w}
                  type="button"
                  onClick={() => setWindowDays(w)}
                  className={`num px-3 py-1 rounded-[4px] text-xs font-medium transition cursor-pointer ${
                    windowDays === w
                      ? "bg-[var(--accent)] text-white"
                      : "text-[var(--text-secondary)] hover:text-[var(--navy)]"
                  }`}
                >
                  {w}d
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* 4-model unified comparison band */}
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 divide-y sm:divide-y-0 xl:divide-x divide-[var(--border)]">
          {selectedLatest.map((row) => {
            const color = MODEL_COLORS[row.model] ?? "#2468b8";
            return (
              <div
                key={row.model}
                className="p-4 sm:p-5 flex flex-col justify-between sm:border-r xl:border-r-0 sm:even:border-r-0 sm:nth-[3]:border-t sm:nth-[4]:border-t xl:nth-[3]:border-t-0 xl:nth-[4]:border-t-0 border-[var(--border)]"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-2 text-[13px] font-semibold text-[var(--navy)]">
                      <span className="h-2.5 w-2.5 rounded-[2px]" style={{ backgroundColor: color }} />
                      {row.model}
                    </span>
                    <span className="num text-[10.5px] text-[var(--muted)]">
                      {Math.round(row.confidence * 100)}% · {row.window}d
                    </span>
                  </div>
                  <p className="text-[11px] text-[var(--muted)] mt-1.5 leading-snug">
                    {MODEL_NOTES[row.model] ?? ""}
                  </p>
                </div>
                <div className="mt-4 grid grid-cols-2 gap-3 pt-3 border-t border-[#edf1f5]">
                  <div>
                    <div className="text-[10.5px] text-[var(--muted)]">1d VaR</div>
                    <div className="num text-[18px] font-semibold text-[var(--navy)] mt-0.5 leading-tight">
                      {fmtPct(row.var, 2)}
                    </div>
                    <div className="num text-[11px] text-[var(--text-secondary)] mt-0.5">{fmtInr(row.var_inr)}</div>
                  </div>
                  <div>
                    <div className="text-[10.5px] text-[var(--muted)]">1d ES</div>
                    <div className="num text-[18px] font-semibold mt-0.5 leading-tight" style={{ color }}>
                      {fmtPct(row.es, 2)}
                    </div>
                    <div className="num text-[11px] text-[var(--text-secondary)] mt-0.5">{fmtInr(row.es_inr)}</div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Rolling VaR & ES */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="card p-5">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">
            Rolling {Math.round(confidence * 100)}% VaR ({windowDays}-day window)
          </h3>
          <p className="text-[12px] text-[var(--muted)] mt-0.5">
            Forecast for day t uses information strictly through day t − 1
          </p>
          <div className="h-[285px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rolling} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={CHART_GRID} vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={44} tick={{ fontSize: 11, fill: CHART_AXIS }} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
                <YAxis tickFormatter={(v) => `${(v * 100).toFixed(1)}%`} tick={{ fontSize: 11, fill: CHART_AXIS }} width={48} axisLine={false} tickLine={false} />
                <Tooltip content={<ChartTooltip valueFormatter={(v) => fmtPct(v, 2)} />} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {meta.models.map((m) => (
                  <Line
                    key={m}
                    type="monotone"
                    dataKey={`${m}_var`}
                    name={m}
                    stroke={MODEL_COLORS[m]}
                    strokeDasharray={MODEL_DASH[m]}
                    dot={false}
                    strokeWidth={1.7}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">
            Rolling {Math.round(confidence * 100)}% Expected Shortfall ({windowDays}-day window)
          </h3>
          <p className="text-[12px] text-[var(--muted)] mt-0.5">Average loss conditional on exceeding VaR</p>
          <div className="h-[285px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rolling} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={CHART_GRID} vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={44} tick={{ fontSize: 11, fill: CHART_AXIS }} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
                <YAxis tickFormatter={(v) => `${(v * 100).toFixed(1)}%`} tick={{ fontSize: 11, fill: CHART_AXIS }} width={48} axisLine={false} tickLine={false} />
                <Tooltip content={<ChartTooltip valueFormatter={(v) => fmtPct(v, 2)} />} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {meta.models.map((m) => (
                  <Line
                    key={m}
                    type="monotone"
                    dataKey={`${m}_es`}
                    name={m}
                    stroke={MODEL_COLORS[m]}
                    strokeDasharray={MODEL_DASH[m]}
                    dot={false}
                    strokeWidth={1.7}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Distribution histogram vs Normal + Shape/Uncertainty */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="card p-5 xl:col-span-7">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">Daily Return Distribution vs. Normal Curve</h3>
          <p className="text-[12px] text-[var(--muted)] mt-0.5">
            Fat tails and skewness explain why Gaussian VaR models frequently underestimate tail risk
          </p>
          <div className="h-[280px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={risk.histogram} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={CHART_GRID} vertical={false} />
                <XAxis dataKey="midPct" tickFormatter={(v) => `${v}%`} minTickGap={24} tick={{ fontSize: 11, fill: CHART_AXIS }} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
                <YAxis tick={{ fontSize: 11, fill: CHART_AXIS }} width={42} axisLine={false} tickLine={false} />
                <Tooltip
                  content={
                    <ChartTooltip
                      labelIsDate={false}
                      labelFormatter={(l) => `Return bin ≈ ${l}%`}
                      valueFormatter={(v, n) => (n === "Actual days" ? `${Math.round(v)} days` : v.toFixed(1))}
                    />
                  }
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="actual" name="Actual days" fill="#2468b8" fillOpacity={0.72} radius={[2, 2, 0, 0]} />
                <Line type="monotone" dataKey="normalExpected" name="Normal fit" stroke="#b83b42" strokeWidth={2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card overflow-hidden xl:col-span-5">
          <div className="px-5 py-3.5 border-b border-[var(--border)]">
            <h3 className="text-[14px] font-semibold text-[var(--navy)] inline-flex items-center gap-1.5">
              Distribution Shape
              <MetricHelp
                title="Excess Kurtosis"
                body="A Normal distribution has excess kurtosis = 0. Values well above 0 indicate fat tails and more frequent extreme swings."
              />
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Period</th>
                  <th className="text-right">Vol/d</th>
                  <th className="text-right">Skew</th>
                  <th className="text-right">Ex. Kurt.</th>
                  <th className="text-right">Worst</th>
                </tr>
              </thead>
              <tbody>
                {risk.shape.map((r) => (
                  <tr key={r.period}>
                    <td className="font-medium text-[var(--navy)]">{r.period}</td>
                    <td className="text-right num">{fmtPct(r.volatility, 2)}</td>
                    <td className="text-right num">{r.skewness.toFixed(2)}</td>
                    <td className="text-right num">{r.excess_kurtosis.toFixed(2)}</td>
                    <td className="text-right num text-[var(--bad)]">{fmtPct(r.worst_day, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="px-5 py-3 border-t border-b border-[var(--border)] bg-[var(--surface-subtle)]">
            <h4 className="text-[12px] font-semibold text-[var(--navy)]">
              Tail-Sample Uncertainty (Historical, 90% bootstrap CI)
            </h4>
          </div>
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Conf.</th>
                  <th>Win.</th>
                  <th className="text-right">In ES</th>
                  <th className="text-right">VaR 90% CI</th>
                  <th className="text-right">ES 90% CI</th>
                </tr>
              </thead>
              <tbody>
                {risk.uncertainty.map((u) => (
                  <tr key={`${u.confidence}-${u.window}`}>
                    <td className="num">{Math.round(u.confidence * 100)}%</td>
                    <td className="num">{u.window}d</td>
                    <td className="text-right num">{u.days_in_es}</td>
                    <td className="text-right num whitespace-nowrap">
                      {fmtPct(u.var_low, 2)}–{fmtPct(u.var_high, 2)}
                    </td>
                    <td className="text-right num whitespace-nowrap">
                      {fmtPct(u.es_low, 2)}–{fmtPct(u.es_high, 2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* 252 vs 500 comparison */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border)]">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">Estimation Window Comparison (252d vs. 500d)</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>Conf.</th>
                <th>Model</th>
                <th>Window</th>
                <th className="text-right">Avg VaR</th>
                <th className="text-right">Low VaR</th>
                <th className="text-right">High VaR</th>
                <th className="text-right">Avg ES</th>
                <th className="text-right">High ES</th>
              </tr>
            </thead>
            <tbody>
              {risk.windowComparison.map((row) => (
                <tr key={`${row.confidence}-${row.model}-${row.window}`}>
                  <td className="num">{Math.round(row.confidence * 100)}%</td>
                  <td className="font-medium text-[var(--navy)]">{row.model}</td>
                  <td className="num">{row.window}d</td>
                  <td className="text-right num">{fmtPct(row.average_var, 2)}</td>
                  <td className="text-right num">{fmtPct(row.lowest_var, 2)}</td>
                  <td className="text-right num">{fmtPct(row.highest_var, 2)}</td>
                  <td className="text-right num">{fmtPct(row.average_es, 2)}</td>
                  <td className="text-right num">{fmtPct(row.highest_es, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
