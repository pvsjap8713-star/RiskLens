"use client";

import { useState } from "react";
import { BarChart, Bar, Cell, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceLine } from "recharts";
import { Download, SlidersHorizontal } from "lucide-react";
import type { CustomStressPayload, PortfolioMode, PortfolioPayload } from "@/lib/types";
import { fmtDate, fmtInr, fmtPct } from "@/lib/format";

interface StressTabProps {
  data: PortfolioPayload;
  appliedMode: PortfolioMode;
  appliedWeightsPct: Record<string, number>;
  appliedAmountsInr: Record<string, number>;
  appliedPortfolioValue: number;
  appliedRf: number;
}

export function StressTab({
  data,
  appliedMode,
  appliedWeightsPct,
  appliedAmountsInr,
  appliedPortfolioValue,
  appliedRf,
}: StressTabProps) {
  const { stress, meta } = data;
  const [selectedCrisis, setSelectedCrisis] = useState<string>(stress.crises[0]?.crisis ?? "");
  const activePath = stress.crisisPaths[selectedCrisis] ?? [];

  const [scenarioName, setScenarioName] = useState("My custom stress test");
  const [classShocksPct, setClassShocksPct] = useState<Record<string, number>>({
    Equity: -20,
    Hybrid: -10,
    "Precious metal": 5,
    "Debt or cash": 0,
  });
  const [customResult, setCustomResult] = useState<CustomStressPayload | null>(null);
  const [customLoading, setCustomLoading] = useState(false);
  const [customError, setCustomError] = useState<string | null>(null);

  async function runCustomStress() {
    setCustomLoading(true);
    setCustomError(null);
    try {
      const classShocks: Record<string, number> = {};
      for (const [k, v] of Object.entries(classShocksPct)) {
        classShocks[k] = v / 100;
      }
      const portfolio =
        appliedMode === "amount"
          ? { mode: "amount" as const, amounts: appliedAmountsInr, riskFreeRate: appliedRf }
          : { mode: "percent" as const, weights: appliedWeightsPct, portfolioValueInr: appliedPortfolioValue, riskFreeRate: appliedRf };
      const res = await fetch("/api/v1/stress/custom", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ portfolio, scenarioName, classShocks }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Error ${res.status}` }));
        throw new Error(err.detail || "Custom stress failed");
      }
      setCustomResult((await res.json()) as CustomStressPayload);
    } catch (err) {
      setCustomError(err instanceof Error ? err.message : "Custom stress failed.");
    } finally {
      setCustomLoading(false);
    }
  }

  function downloadCustomCsv() {
    if (!customResult) return;
    const header = "ticker,name,asset_class,weight,shock,shock_source,contribution,impact_inr\n";
    const lines = customResult.holdings.map(
      (h) => `${h.ticker},"${h.name}",${h.assetClass},${h.weight},${h.shock},"${h.shockSource}",${h.contribution},${h.impactInr}`,
    );
    const total = `\nPORTFOLIO,"${customResult.scenario}",ALL,1.0,,total,${customResult.portfolioReturn},${customResult.portfolioInr}\n`;
    const blob = new Blob([header + lines.join("\n") + total], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "risklens_custom_stress.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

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

      {/* Custom User-Defined Stress Shock Builder */}
      <div className="card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#10203c] flex items-center gap-2">
              <SlidersHorizontal className="w-4 h-4 text-[#1b64be]" />
              Custom Stress Shock Builder (By Asset Class)
            </h3>
            <p className="text-xs text-[var(--muted)] mt-0.5">
              Enter your own one-step shocks (−100% to +100%). Applied deterministically to <strong>{fmtInr(meta.portfolioValueInr)}</strong> — no probability attached.
            </p>
          </div>
          <span className="rounded-full bg-amber-50 border border-amber-200 px-2.5 py-1 text-[10px] font-semibold text-amber-800 uppercase">
            User-defined assumption
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-3 mt-4">
          <label className="text-xs">
            <span className="block text-[11px] font-medium text-slate-600 mb-1">Scenario name</span>
            <input
              type="text"
              value={scenarioName}
              onChange={(e) => setScenarioName(e.target.value)}
              className="w-full rounded-md border border-[var(--border)] px-2.5 py-1.5 text-xs"
            />
          </label>
          {Object.entries(classShocksPct).map(([cls, pct]) => (
            <label key={cls} className="text-xs">
              <span className="block text-[11px] font-medium text-slate-600 mb-1">{cls} shock (%)</span>
              <input
                type="number"
                min={-100}
                max={100}
                step={5}
                value={pct}
                onChange={(e) => setClassShocksPct((prev) => ({ ...prev, [cls]: Number(e.target.value) }))}
                className="w-full rounded-md border border-[var(--border)] px-2.5 py-1.5 text-xs tabular text-right"
              />
            </label>
          ))}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={customLoading}
            onClick={() => void runCustomStress()}
            className="rounded-md bg-[#10203c] hover:bg-[#1b3158] disabled:opacity-50 text-white px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            {customLoading ? "Calculating..." : "Calculate Custom Stress"}
          </button>
          {customResult && (
            <button
              type="button"
              onClick={downloadCustomCsv}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-white hover:bg-slate-50 text-[#10203c] px-3.5 py-2 text-xs font-semibold cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" /> Export Scenario CSV
            </button>
          )}
        </div>
        {customError && <p className="mt-2 text-xs text-red-700">{customError}</p>}

        {customResult && (
          <div className="mt-4 overflow-x-auto">
            <div className="mb-3 rounded-md bg-slate-50 border border-slate-200 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-[#10203c]">{customResult.scenario}</span>
              <span className={`font-bold tabular text-sm ${customResult.portfolioReturn < 0 ? "text-red-700" : "text-emerald-700"}`}>
                {fmtPct(customResult.portfolioReturn, 2, true)} · {fmtInr(customResult.portfolioInr)}
              </span>
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Holding</th>
                  <th>Class</th>
                  <th className="text-right">Weight</th>
                  <th className="text-right">Shock</th>
                  <th className="text-right">Contribution</th>
                  <th className="text-right">Impact (₹)</th>
                </tr>
              </thead>
              <tbody>
                {customResult.holdings.slice(0, 20).map((h) => (
                  <tr key={h.ticker}>
                    <td className="font-medium text-slate-900">{h.name}</td>
                    <td className="text-[var(--muted)]">{h.assetClass}</td>
                    <td className="text-right">{fmtPct(h.weight, 1)}</td>
                    <td className="text-right">{fmtPct(h.shock, 1, true)}</td>
                    <td className={`text-right ${h.contribution < 0 ? "text-red-700" : "text-emerald-700"}`}>
                      {fmtPct(h.contribution, 2, true)}
                    </td>
                    <td className={`text-right font-semibold whitespace-nowrap ${h.impactInr < 0 ? "text-red-700" : "text-emerald-700"}`}>
                      {fmtInr(h.impactInr)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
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
