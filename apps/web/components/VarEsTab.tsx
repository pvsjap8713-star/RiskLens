"use client";

import { useState } from "react";
import {
  LineChart,
  Line,
  ComposedChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import type { PortfolioPayload } from "@/lib/types";
import { MODEL_COLORS, fmtDate, fmtInr, fmtPct, shortDateAxis } from "@/lib/format";

interface VarEsTabProps {
  data: PortfolioPayload;
}

export function VarEsTab({ data }: VarEsTabProps) {
  const { risk, meta } = data;
  const [confidence, setConfidence] = useState<number>(meta.confidenceLevels[0] ?? 0.99);
  const [windowDays, setWindowDays] = useState<number>(meta.windows[0] ?? 252);

  const selectedLatest = risk.latest.filter((r) => r.window === windowDays && Math.abs(r.confidence - confidence) < 1e-6);
  const rollingKey = `${windowDays}_${Math.round(confidence * 100)}`;
  const rawRolling = risk.rolling[rollingKey] ?? [];
  const rolling = rawRolling.filter((_, i) => i % 3 === 0 || i === rawRolling.length - 1);

  return (
    <div className="space-y-5">
      {/* Controls */}
      <div className="card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-[#10203c]">One-Day-Ahead Value at Risk &amp; Expected Shortfall</h3>
          <p className="text-xs text-[var(--muted)]">
            Positive numbers denote potential loss magnitudes · EWMA λ = {meta.ewmaLambda} · Hypothetical {fmtInr(meta.portfolioValueInr)} portfolio
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md border border-[var(--border)] p-0.5 bg-slate-50">
            {meta.confidenceLevels.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setConfidence(c)}
                className={`px-3 py-1 rounded text-xs font-semibold transition ${
                  Math.abs(confidence - c) < 1e-6 ? "bg-[#10203c] text-white" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {Math.round(c * 100)}%
              </button>
            ))}
          </div>
          <div className="inline-flex rounded-md border border-[var(--border)] p-0.5 bg-slate-50">
            {meta.windows.map((w) => (
              <button
                key={w}
                type="button"
                onClick={() => setWindowDays(w)}
                className={`px-3 py-1 rounded text-xs font-semibold transition ${
                  windowDays === w ? "bg-[#1b64be] text-white" : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {w}d window
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* 4 model cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {selectedLatest.map((row) => (
          <div
            key={row.model}
            className="card p-4 border-t-4"
            style={{ borderTopColor: MODEL_COLORS[row.model] ?? "#1b64be" }}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-[#10203c]">{row.model}</span>
              <span className="text-[10px] font-medium text-[var(--muted)]">
                {Math.round(row.confidence * 100)}% · {row.window}d
              </span>
            </div>
            <div className="mt-3 space-y-2">
              <div>
                <div className="text-[10.5px] uppercase tracking-wide text-[var(--muted)]">1-day VaR</div>
                <div className="text-xl font-bold text-[#10203c] tabular">{fmtPct(row.var, 2)}</div>
                <div className="text-[11px] text-[var(--muted)] tabular">{fmtInr(row.var_inr)}</div>
              </div>
              <div className="pt-2 border-t border-slate-100">
                <div className="text-[10.5px] uppercase tracking-wide text-[var(--muted)]">Expected Shortfall</div>
                <div className="text-base font-bold tabular" style={{ color: MODEL_COLORS[row.model] ?? "#1b64be" }}>
                  {fmtPct(row.es, 2)}
                </div>
                <div className="text-[11px] text-[var(--muted)] tabular">{fmtInr(row.es_inr)}</div>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Rolling VaR & ES */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-[#10203c]">
            Rolling {Math.round(confidence * 100)}% VaR ({windowDays}-day window)
          </h3>
          <p className="text-xs text-[var(--muted)] mt-0.5">Causal forecasts: day t uses returns through day t − 1 only</p>
          <div className="h-[280px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rolling} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={42} tick={{ fontSize: 11, fill: "#5a6b84" }} />
                <YAxis tickFormatter={(v) => `${(v * 100).toFixed(1)}%`} tick={{ fontSize: 11, fill: "#5a6b84" }} width={48} />
                <Tooltip labelFormatter={(l) => fmtDate(String(l))} formatter={(v: number) => fmtPct(v, 2)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {meta.models.map((m) => (
                  <Line key={m} type="monotone" dataKey={`${m}_var`} name={m} stroke={MODEL_COLORS[m]} dot={false} strokeWidth={1.7} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <h3 className="text-sm font-semibold text-[#10203c]">
            Rolling {Math.round(confidence * 100)}% Expected Shortfall ({windowDays}-day window)
          </h3>
          <p className="text-xs text-[var(--muted)] mt-0.5">Average loss beyond the VaR threshold</p>
          <div className="h-[280px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rolling} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={42} tick={{ fontSize: 11, fill: "#5a6b84" }} />
                <YAxis tickFormatter={(v) => `${(v * 100).toFixed(1)}%`} tick={{ fontSize: 11, fill: "#5a6b84" }} width={48} />
                <Tooltip labelFormatter={(l) => fmtDate(String(l))} formatter={(v: number) => fmtPct(v, 2)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {meta.models.map((m) => (
                  <Line key={m} type="monotone" dataKey={`${m}_es`} name={m} stroke={MODEL_COLORS[m]} dot={false} strokeWidth={1.7} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Distribution histogram vs Normal */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="card p-5 xl:col-span-7">
          <h3 className="text-sm font-semibold text-[#10203c]">Daily Return Distribution vs. Normal Curve</h3>
          <p className="text-xs text-[var(--muted)] mt-0.5">
            Fat tails and skewness explain why parametric Normal VaR often understates extreme losses
          </p>
          <div className="h-[260px] mt-3">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={risk.histogram} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                <XAxis dataKey="midPct" tickFormatter={(v) => `${v}%`} minTickGap={24} tick={{ fontSize: 11, fill: "#5a6b84" }} />
                <YAxis tick={{ fontSize: 11, fill: "#5a6b84" }} width={42} />
                <Tooltip labelFormatter={(l) => `Return ~${l}%`} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="actual" name="Actual days" fill="#1b64be" fillOpacity={0.78} radius={[2, 2, 0, 0]} />
                <Line type="monotone" dataKey="normalExpected" name="Normal fit" stroke="#b91c1c" strokeWidth={2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5 xl:col-span-5 overflow-x-auto">
          <h3 className="text-sm font-semibold text-[#10203c]">Distribution Shape</h3>
          <table className="data-table mt-3">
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
                  <td className="font-medium text-slate-900">{r.period}</td>
                  <td className="text-right">{fmtPct(r.volatility, 2)}</td>
                  <td className="text-right">{r.skewness.toFixed(2)}</td>
                  <td className="text-right">{r.excess_kurtosis.toFixed(2)}</td>
                  <td className="text-right text-red-700">{fmtPct(r.worst_day, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h4 className="text-xs font-semibold text-[#10203c] mt-5 mb-2">
            Tail-Sample Uncertainty (Historical, 90% bootstrap CI)
          </h4>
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
                  <td>{Math.round(u.confidence * 100)}%</td>
                  <td>{u.window}d</td>
                  <td className="text-right">{u.days_in_es}</td>
                  <td className="text-right whitespace-nowrap">
                    {fmtPct(u.var_low, 2)}–{fmtPct(u.var_high, 2)}
                  </td>
                  <td className="text-right whitespace-nowrap">
                    {fmtPct(u.es_low, 2)}–{fmtPct(u.es_high, 2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* 252 vs 500 comparison */}
      <div className="card p-5 overflow-x-auto">
        <h3 className="text-sm font-semibold text-[#10203c]">Window Comparison (252d vs. 500d)</h3>
        <table className="data-table mt-3">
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
                <td>{Math.round(row.confidence * 100)}%</td>
                <td className="font-medium text-slate-900">{row.model}</td>
                <td>{row.window}d</td>
                <td className="text-right">{fmtPct(row.average_var, 2)}</td>
                <td className="text-right">{fmtPct(row.lowest_var, 2)}</td>
                <td className="text-right">{fmtPct(row.highest_var, 2)}</td>
                <td className="text-right">{fmtPct(row.average_es, 2)}</td>
                <td className="text-right">{fmtPct(row.highest_es, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
