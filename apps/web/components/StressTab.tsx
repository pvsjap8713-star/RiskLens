"use client";

import { useState } from "react";
import { BarChart, Bar, Cell, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine } from "recharts";
import type { PortfolioPayload } from "@/lib/types";
import { fmtDate, fmtInr, fmtPct } from "@/lib/format";

interface StressTabProps {
  data: PortfolioPayload;
}

export function StressTab({ data }: StressTabProps) {
  const { stress, meta } = data;
  const [selectedCrisis, setSelectedCrisis] = useState<string>(stress.crises[0]?.crisis ?? "");
  const activePath = stress.crisisPaths[selectedCrisis] ?? [];

  return (
    <div className="space-y-5">
      {/* Historical crises */}
      <div className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#10203c]">Historical Market Crises</h3>
            <p className="text-xs text-[var(--muted)] mt-0.5">
              Realised past episodes replayed with today&apos;s daily-rebalanced weights (not a prediction)
            </p>
          </div>
          <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[10px] font-semibold text-slate-600 uppercase">
            Historical observations
          </span>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 mt-4">
          <div className="xl:col-span-6 h-[270px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={stress.crises.map((c) => ({ name: c.crisis, ret: Number((c.portfolio_return * 100).toFixed(2)) }))}
                layout="vertical"
                margin={{ top: 4, right: 20, left: 10, bottom: 4 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" horizontal={false} />
                <XAxis type="number" tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: "#5a6b84" }} />
                <YAxis type="category" dataKey="name" width={145} tick={{ fontSize: 10.5, fill: "#334155" }} />
                <Tooltip formatter={(v: number) => `${v.toFixed(2)}%`} />
                <ReferenceLine x={0} stroke="#64748b" />
                <Bar dataKey="ret" radius={[0, 4, 4, 0]}>
                  {stress.crises.map((c) => (
                    <Cell key={c.crisis} fill={c.portfolio_return < 0 ? "#b91c1c" : "#0f766e"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="xl:col-span-6">
            <div className="flex items-center justify-between gap-2 mb-2">
              <span className="text-xs font-semibold text-[#10203c]">Crisis Path (INR 100 at prior close)</span>
              <select
                value={selectedCrisis}
                onChange={(e) => setSelectedCrisis(e.target.value)}
                className="rounded border border-[var(--border)] bg-white px-2.5 py-1 text-xs text-slate-800"
              >
                {stress.crises.map((c) => (
                  <option key={c.crisis} value={c.crisis}>
                    {c.crisis}
                  </option>
                ))}
              </select>
            </div>
            <div className="h-[235px]">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={activePath} margin={{ top: 6, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                  <XAxis dataKey="date" tick={{ fontSize: 10.5, fill: "#5a6b84" }} minTickGap={28} />
                  <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11, fill: "#5a6b84" }} width={44} />
                  <Tooltip labelFormatter={(l) => fmtDate(String(l))} formatter={(v: number) => `INR ${v.toFixed(2)}`} />
                  <ReferenceLine y={100} stroke="#94a3b8" strokeDasharray="4 4" />
                  <Line type="monotone" dataKey="value" stroke="#10203c" strokeWidth={2.2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        <div className="overflow-x-auto mt-4">
          <table className="data-table">
            <thead>
              <tr>
                <th>Crisis</th>
                <th>Period</th>
                <th className="text-right">Days</th>
                <th className="text-right">Portfolio</th>
                <th className="text-right">In rupees</th>
                <th className="text-right">Worst day</th>
                <th>Context</th>
              </tr>
            </thead>
            <tbody>
              {stress.crises.map((c) => (
                <tr key={c.crisis}>
                  <td className="font-medium text-slate-900 whitespace-nowrap">{c.crisis}</td>
                  <td className="text-[var(--muted)] whitespace-nowrap">
                    {fmtDate(c.start)} – {fmtDate(c.end)}
                  </td>
                  <td className="text-right">{c.trading_days}</td>
                  <td className={`text-right font-semibold ${c.portfolio_return < 0 ? "text-red-700" : "text-emerald-700"}`}>
                    {fmtPct(c.portfolio_return, 1, true)}
                  </td>
                  <td className="text-right whitespace-nowrap">{fmtInr(c.portfolio_return * meta.portfolioValueInr)}</td>
                  <td className="text-right whitespace-nowrap text-red-700">
                    {fmtPct(c.worst_day_return, 1)} ({fmtDate(c.worst_day)})
                  </td>
                  <td className="text-[var(--muted)] text-xs min-w-[200px]">{c.what_happened}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Hypothetical scenarios */}
      <div className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#10203c]">Hypothetical Stress Scenarios</h3>
            <p className="text-xs text-[var(--muted)] mt-0.5">
              Invented round-number shocks — <strong>no probability is attached</strong> and these are not forecasts
            </p>
          </div>
          <span className="rounded-full bg-amber-50 border border-amber-200 px-2.5 py-1 text-[10px] font-semibold text-amber-800 uppercase">
            Hypothetical assumption
          </span>
        </div>

        <div className="overflow-x-auto mt-4">
          <table className="data-table">
            <thead>
              <tr>
                <th>Scenario</th>
                <th className="text-right">Portfolio impact</th>
                <th className="text-right">Rupee impact</th>
                <th>Asset assumptions (weight × shock)</th>
              </tr>
            </thead>
            <tbody>
              {stress.scenarios.map((s) => (
                <tr key={s.scenario}>
                  <td className="font-medium text-slate-900 whitespace-nowrap">{s.scenario}</td>
                  <td className={`text-right font-semibold ${s.portfolioReturn < 0 ? "text-red-700" : "text-emerald-700"}`}>
                    {fmtPct(s.portfolioReturn, 1, true)}
                  </td>
                  <td className="text-right whitespace-nowrap">{fmtInr(s.portfolioInr)}</td>
                  <td className="text-xs text-[var(--muted)]">
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(s.assumptions).map(([name, shock]) => (
                        <span key={name} className="rounded bg-slate-100 px-1.5 py-0.5 whitespace-nowrap">
                          {name.split(" ")[0]}: <strong>{fmtPct(shock, 0, true)}</strong>
                        </span>
                      ))}
                      {s.truncated && (
                        <span className="text-[10.5px] italic text-slate-500">Top 10 shown; impact covers all holdings</span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Volatility regimes */}
      <div className="card p-5">
        <h3 className="text-sm font-semibold text-[#10203c]">Normal vs. Volatile Regimes (Hindsight Classification)</h3>
        <p className="text-xs text-[var(--muted)] mt-0.5">
          Full-sample 20-day volatility threshold = {fmtPct(stress.regimeThreshold, 2)} daily (for describing the past, not live signalling)
        </p>
        <div className="overflow-x-auto mt-3">
          <table className="data-table">
            <thead>
              <tr>
                <th>Regime</th>
                <th className="text-right">Days</th>
                <th className="text-right">Share</th>
                <th className="text-right">Daily vol</th>
                <th className="text-right">Avg corr</th>
                <th className="text-right">Days &lt; −2%</th>
                <th className="text-right">Worst day</th>
              </tr>
            </thead>
            <tbody>
              {stress.regimes.map((r) => (
                <tr key={r.regime}>
                  <td className="font-semibold text-slate-900">{r.regime}</td>
                  <td className="text-right">{r.days.toLocaleString("en-IN")}</td>
                  <td className="text-right">{fmtPct(r.share_of_days, 1)}</td>
                  <td className="text-right">{fmtPct(r.daily_volatility, 2)}</td>
                  <td className="text-right font-semibold text-[#1b64be]">
                    {r.average_correlation !== null ? r.average_correlation.toFixed(2) : "N/A"}
                  </td>
                  <td className="text-right">{fmtPct(r.share_of_days_losing_2_percent, 1)}</td>
                  <td className="text-right text-red-700">{fmtPct(r.worst_day, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
