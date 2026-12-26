"use client";

import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, SlidersHorizontal } from "lucide-react";
import type { CustomStressPayload, PortfolioMode, PortfolioPayload } from "@/lib/types";
import { CHART_AXIS, CHART_GRID, directionMark, fmtDate, fmtInr, fmtPct } from "@/lib/format";
import { ChartTooltip } from "./ui/ChartTooltip";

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

  const worstCrisis = [...stress.crises].sort((a, b) => a.portfolio_return - b.portfolio_return)[0];

  return (
    <div className="space-y-5">
      {/* Historical crises */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[14px] font-semibold text-[var(--navy)]">Historical Market Crises</h2>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Realised episodes replayed with today&apos;s daily-rebalanced weights (not a prediction)
            </p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {worstCrisis && (
              <span className="tag bg-[var(--bad-soft)] text-[var(--bad)] border border-[#e8c4c6] num">
                Worst: {worstCrisis.crisis} ({fmtPct(worstCrisis.portfolio_return, 1)})
              </span>
            )}
            <span className="tag bg-[var(--surface-tint)] text-[var(--text-secondary)] border border-[var(--border)]">
              Historical observations
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 p-5 border-b border-[var(--border)]">
          <div className="xl:col-span-6 h-[270px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={stress.crises.map((c) => ({
                  name: c.crisis,
                  ret: Number((c.portfolio_return * 100).toFixed(2)),
                }))}
                layout="vertical"
                margin={{ top: 4, right: 20, left: 6, bottom: 4 }}
              >
                <CartesianGrid stroke={CHART_GRID} horizontal={false} />
                <XAxis type="number" tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11, fill: CHART_AXIS }} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
                <YAxis type="category" dataKey="name" width={148} tick={{ fontSize: 11, fill: "#334155" }} axisLine={false} tickLine={false} />
                <Tooltip content={<ChartTooltip labelIsDate={false} valueFormatter={(v) => `${v > 0 ? "+" : ""}${v.toFixed(2)}%`} />} />
                <ReferenceLine x={0} stroke="#64748b" />
                <Bar dataKey="ret" name="Episode return" radius={[0, 2, 2, 0]}>
                  {stress.crises.map((c) => (
                    <Cell key={c.crisis} fill={c.portfolio_return < 0 ? "#b54045" : "#1b6b52"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="xl:col-span-6">
            <div className="flex items-center justify-between gap-2 mb-2.5 flex-wrap">
              <span className="text-[12px] font-semibold text-[var(--navy)]">Episode Path (₹100 at prior close)</span>
              <select
                aria-label="Select historical crisis episode"
                value={selectedCrisis}
                onChange={(e) => setSelectedCrisis(e.target.value)}
                className="rounded-[5px] border border-[var(--border-strong)] bg-white px-2.5 py-1 text-xs text-[var(--text)] focus:border-[var(--accent)] focus:outline-none"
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
                  <CartesianGrid stroke={CHART_GRID} vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 10.5, fill: CHART_AXIS }} minTickGap={28} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
                  <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11, fill: CHART_AXIS }} width={44} axisLine={false} tickLine={false} />
                  <Tooltip content={<ChartTooltip valueFormatter={(v) => `₹${v.toFixed(2)}`} />} />
                  <ReferenceLine y={100} stroke="#999488" strokeDasharray="4 4" />
                  <Line type="monotone" dataKey="value" name="Portfolio" stroke="#1b231f" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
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
                  <td className="font-medium text-[var(--navy)] whitespace-nowrap">{c.crisis}</td>
                  <td className="text-[var(--muted)] whitespace-nowrap">
                    {fmtDate(c.start)} – {fmtDate(c.end)}
                  </td>
                  <td className="text-right num">{c.trading_days}</td>
                  <td className={`text-right num font-semibold whitespace-nowrap ${c.portfolio_return < 0 ? "text-[var(--bad)]" : "text-[var(--good)]"}`}>
                    <span className="text-[10px] mr-0.5">{directionMark(c.portfolio_return)}</span>
                    {fmtPct(c.portfolio_return, 1, true)}
                  </td>
                  <td className="text-right num whitespace-nowrap">{fmtInr(c.portfolio_return * meta.portfolioValueInr)}</td>
                  <td className="text-right num whitespace-nowrap text-[var(--bad)]">
                    {fmtPct(c.worst_day_return, 1)} <span className="text-[var(--muted)] font-sans">({fmtDate(c.worst_day)})</span>
                  </td>
                  <td className="text-[var(--muted)] text-xs min-w-[200px]">{c.what_happened}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Hypothetical scenarios */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[14px] font-semibold text-[var(--navy)]">Hypothetical Stress Scenarios</h2>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Illustrative round-number shocks — <strong>no probability is attached</strong> and these are not forecasts
            </p>
          </div>
          <span className="tag bg-[var(--warn-soft)] border border-[#e6cfa0] text-[var(--warn)]">
            Hypothetical assumption
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>Scenario</th>
                <th className="text-right">Portfolio impact</th>
                <th className="text-right">Rupee impact</th>
                <th>Asset assumptions (shock)</th>
              </tr>
            </thead>
            <tbody>
              {stress.scenarios.map((s) => (
                <tr key={s.scenario}>
                  <td className="font-medium text-[var(--navy)] whitespace-nowrap">{s.scenario}</td>
                  <td className={`text-right num font-semibold whitespace-nowrap ${s.portfolioReturn < 0 ? "text-[var(--bad)]" : "text-[var(--good)]"}`}>
                    <span className="text-[10px] mr-0.5">{directionMark(s.portfolioReturn)}</span>
                    {fmtPct(s.portfolioReturn, 1, true)}
                  </td>
                  <td className="text-right num whitespace-nowrap">{fmtInr(s.portfolioInr, true)}</td>
                  <td className="text-xs text-[var(--muted)]">
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(s.assumptions).map(([name, shock]) => (
                        <span key={name} className="tag bg-[var(--surface-tint)] text-[var(--text-secondary)] border border-[var(--border)]">
                          {name.split(" ")[0]}: <strong className="num text-[var(--navy)]">{fmtPct(shock, 0, true)}</strong>
                        </span>
                      ))}
                      {s.truncated && (
                        <span className="text-[10.5px] italic text-[var(--muted)] self-center">
                          Top 10 shown; impact covers all holdings
                        </span>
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
        <div className="panel-header">
          <div>
            <h2 className="text-[14px] font-semibold text-[var(--navy)] flex items-center gap-2">
              <SlidersHorizontal className="w-4 h-4 text-[var(--accent)]" />
              Custom Stress Shock Builder (by Asset Class)
            </h2>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Define one-step shocks (−100% to +100%), applied deterministically to{" "}
              <strong className="num text-[var(--navy)]">{fmtInr(meta.portfolioValueInr)}</strong> — no probability attached.
            </p>
          </div>
          <span className="tag bg-[var(--warn-soft)] border border-[#e6cfa0] text-[var(--warn)]">
            User-defined assumption
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-3 mt-4">
          <label className="text-xs">
            <span className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">Scenario name</span>
            <input
              type="text"
              value={scenarioName}
              onChange={(e) => setScenarioName(e.target.value)}
              className="w-full rounded-[5px] border border-[var(--border-strong)] px-2.5 py-1.5 text-xs focus:border-[var(--accent)] focus:outline-none"
            />
          </label>
          {Object.entries(classShocksPct).map(([cls, pct]) => (
            <label key={cls} className="text-xs">
              <span className="block text-[11px] font-medium text-[var(--text-secondary)] mb-1">{cls} shock (%)</span>
              <input
                type="number"
                min={-100}
                max={100}
                step={5}
                value={pct}
                onChange={(e) => setClassShocksPct((prev) => ({ ...prev, [cls]: Number(e.target.value) }))}
                className="num w-full rounded-[5px] border border-[var(--border-strong)] px-2.5 py-1.5 text-xs text-right focus:border-[var(--accent)] focus:outline-none"
              />
            </label>
          ))}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={customLoading}
            onClick={() => void runCustomStress()}
            className="rounded-[5px] bg-[var(--navy)] hover:bg-[var(--navy-muted)] disabled:opacity-50 text-white px-4 py-2 text-xs font-semibold cursor-pointer transition"
          >
            {customLoading ? "Calculating…" : "Calculate Custom Stress"}
          </button>
          {customResult && (
            <button
              type="button"
              onClick={downloadCustomCsv}
              className="inline-flex items-center gap-1.5 rounded-[5px] border border-[var(--border-strong)] bg-white hover:bg-[var(--surface-subtle)] text-[var(--navy)] px-3.5 py-2 text-xs font-medium cursor-pointer transition"
            >
              <Download className="w-3.5 h-3.5" /> Export Scenario CSV
            </button>
          )}
        </div>
        {customError && <p className="mt-2.5 text-xs text-[var(--bad)]">{customError}</p>}

        {customResult && (
          <div className="mt-4 border border-[var(--border)] rounded-[6px] overflow-hidden">
            <div className="bg-[var(--surface-subtle)] border-b border-[var(--border)] px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-[var(--navy)]">{customResult.scenario}</span>
              <span className={`num font-semibold text-sm ${customResult.portfolioReturn < 0 ? "text-[var(--bad)]" : "text-[var(--good)]"}`}>
                {directionMark(customResult.portfolioReturn)} {fmtPct(customResult.portfolioReturn, 2, true)} · {fmtInr(customResult.portfolioInr, true)}
              </span>
            </div>
            <div className="overflow-x-auto">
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
                      <td className="font-medium text-[var(--navy)]">{h.name}</td>
                      <td className="text-[var(--muted)]">{h.assetClass}</td>
                      <td className="text-right num">{fmtPct(h.weight, 1)}</td>
                      <td className="text-right num">{fmtPct(h.shock, 1, true)}</td>
                      <td className={`text-right num ${h.contribution < 0 ? "text-[var(--bad)]" : "text-[var(--good)]"}`}>
                        {fmtPct(h.contribution, 2, true)}
                      </td>
                      <td className={`text-right num font-semibold whitespace-nowrap ${h.impactInr < 0 ? "text-[var(--bad)]" : "text-[var(--good)]"}`}>
                        {fmtInr(h.impactInr, true)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Volatility regimes */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border)]">
          <h2 className="text-[14px] font-semibold text-[var(--navy)]">Normal vs. Volatile Regimes (Hindsight Classification)</h2>
          <p className="text-[12px] text-[var(--muted)] mt-0.5">
            Full-sample 20-day volatility threshold = <span className="num">{fmtPct(stress.regimeThreshold, 2)}</span> daily (descriptive only, not a real-time signal)
          </p>
        </div>
        <div className="overflow-x-auto">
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
                  <td className="font-semibold text-[var(--navy)]">{r.regime}</td>
                  <td className="text-right num">{r.days.toLocaleString("en-IN")}</td>
                  <td className="text-right num">{fmtPct(r.share_of_days, 1)}</td>
                  <td className="text-right num">{fmtPct(r.daily_volatility, 2)}</td>
                  <td className="text-right num font-semibold text-[var(--accent)]">
                    {r.average_correlation !== null ? r.average_correlation.toFixed(2) : "N/A"}
                  </td>
                  <td className="text-right num">{fmtPct(r.share_of_days_losing_2_percent, 1)}</td>
                  <td className="text-right num text-[var(--bad)]">{fmtPct(r.worst_day, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
