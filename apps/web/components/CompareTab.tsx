"use client";

import { useState } from "react";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from "recharts";
import { Download, GitCompare, Sparkles } from "lucide-react";
import type { ComparisonPayload, DataStatus, PortfolioMode, PortfolioPayload } from "@/lib/types";
import { fmtDate, fmtInr, fmtPct, fmtRatio, shortDateAxis } from "@/lib/format";

interface CompareTabProps {
  data: PortfolioPayload;
  status: DataStatus | null;
  appliedMode: PortfolioMode;
  appliedWeightsPct: Record<string, number>;
  appliedAmountsInr: Record<string, number>;
  appliedPortfolioValue: number;
  appliedRf: number;
}

type PresetId = "equal" | "original5" | "add_gold20" | "trim_top10";

function equalWeightsMap(tickers: string[]): Record<string, number> {
  const share = Math.round((100 / tickers.length) * 100) / 100;
  const out: Record<string, number> = {};
  tickers.forEach((t, i) => {
    out[t] = i === tickers.length - 1 ? Math.round((100 - share * (tickers.length - 1)) * 100) / 100 : share;
  });
  return out;
}

function normalizeTo100(raw: Record<string, number>): Record<string, number> {
  const entries = Object.entries(raw).filter(([, v]) => v > 0);
  const total = entries.reduce((acc, [, v]) => acc + v, 0);
  if (total <= 0) return raw;
  const out: Record<string, number> = {};
  let running = 0;
  entries.forEach(([k, v], i) => {
    if (i === entries.length - 1) {
      out[k] = Math.round((100 - running) * 100) / 100;
    } else {
      const pct = Math.round((v / total) * 10000) / 100;
      out[k] = pct;
      running += pct;
    }
  });
  return out;
}

export function CompareTab({
  data,
  status,
  appliedMode,
  appliedWeightsPct,
  appliedAmountsInr,
  appliedPortfolioValue,
  appliedRf,
}: CompareTabProps) {
  const [preset, setPreset] = useState<PresetId>("equal");
  const [labelB, setLabelB] = useState("Equal-weight alternative");
  const [weightsB, setWeightsB] = useState<Record<string, number>>(() =>
    equalWeightsMap(data.holdings.map((h) => h.ticker)),
  );
  const [result, setResult] = useState<ComparisonPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const totalB = Object.values(weightsB).reduce((acc, v) => acc + (Number.isFinite(v) ? v : 0), 0);
  const bValid = Object.keys(weightsB).length >= 1 && Math.abs(totalB - 100) <= 0.005;

  function applyPreset(next: PresetId) {
    setPreset(next);
    setError(null);
    const activeW: Record<string, number> = {};
    for (const h of data.holdings) activeW[h.ticker] = h.weight * 100;
    const tickers = Object.keys(activeW);

    if (next === "equal") {
      setLabelB("Equal-weight alternative");
      setWeightsB(equalWeightsMap(tickers));
    } else if (next === "original5" && status) {
      setLabelB("Original 5-asset baseline");
      setWeightsB({ ...status.defaultWeights });
    } else if (next === "add_gold20") {
      setLabelB("Add 20% Gold ETF (GOLDBEES)");
      const scaled: Record<string, number> = {};
      for (const [k, v] of Object.entries(activeW)) {
        if (k !== "GOLDBEES.NS") scaled[k] = v * 0.8;
      }
      scaled["GOLDBEES.NS"] = (activeW["GOLDBEES.NS"] ?? 0) * 0.8 + 20;
      setWeightsB(normalizeTo100(scaled));
    } else if (next === "trim_top10") {
      const sorted = [...tickers].sort((a, b) => activeW[b] - activeW[a]);
      if (sorted.length < 2) {
        setLabelB("Single holding (unchanged)");
        setWeightsB(activeW);
        return;
      }
      const top = sorted[0];
      const trim = Math.min(10, activeW[top] * 0.5);
      const nextW = { ...activeW };
      nextW[top] -= trim;
      const addEach = trim / (sorted.length - 1);
      for (const t of sorted.slice(1)) nextW[t] += addEach;
      setLabelB(`Trim ${top.replace(".NS", "")} by ${trim.toFixed(0)} pp`);
      setWeightsB(normalizeTo100(nextW));
    }
  }

  function buildBody() {
    const portA =
      appliedMode === "amount"
        ? { mode: "amount" as const, amounts: appliedAmountsInr, riskFreeRate: appliedRf }
        : { mode: "percent" as const, weights: appliedWeightsPct, portfolioValueInr: appliedPortfolioValue, riskFreeRate: appliedRf };
    const portB = {
      mode: "percent" as const,
      weights: weightsB,
      portfolioValueInr: appliedPortfolioValue,
      riskFreeRate: appliedRf,
    };
    return {
      portfolioA: portA,
      portfolioB: portB,
      labelA: "Portfolio A (Active)",
      labelB,
    };
  }

  async function runCompare() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/v1/portfolio/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildBody()),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Comparison failed (${res.status})` }));
        throw new Error(err.detail || "Comparison failed");
      }
      setResult((await res.json()) as ComparisonPayload);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed.");
    } finally {
      setLoading(false);
    }
  }

  async function exportCsv() {
    try {
      const res = await fetch("/api/v1/portfolio/compare/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildBody()),
      });
      if (!res.ok) throw new Error("Export failed");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "risklens_comparison_a_vs_b.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV export failed.");
    }
  }

  return (
    <div className="space-y-5">
      {/* Builder Card */}
      <div className="card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-[#10203c] flex items-center gap-2">
              <GitCompare className="w-4 h-4 text-[#1b64be]" />
              Portfolio A vs. Portfolio B Comparison
            </h3>
            <p className="text-xs text-[var(--muted)] mt-0.5">
              Compares your active portfolio (<strong>A</strong>) against an alternative allocation (<strong>B</strong>) on{" "}
              <strong>identical dates</strong>, value (<strong>{fmtInr(appliedPortfolioValue)}</strong>), and risk-free rate (
              <strong>{(appliedRf * 100).toFixed(2)}%</strong>).
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                ["equal", "Equal weight"],
                ["original5", "Original 5"],
                ["add_gold20", "Add 20% Gold ETF"],
                ["trim_top10", "Trim top -10 pp"],
              ] as const
            ).map(([id, text]) => (
              <button
                key={id}
                type="button"
                onClick={() => applyPreset(id)}
                className={`rounded-md px-2.5 py-1.5 text-[11px] font-semibold border transition cursor-pointer ${
                  preset === id
                    ? "bg-[#10203c] text-white border-[#10203c]"
                    : "bg-white text-slate-700 border-[var(--border)] hover:bg-slate-50"
                }`}
              >
                {text}
              </button>
            ))}
          </div>
        </div>

        {/* Editable Portfolio B weights */}
        <div className="mt-4">
          <div className="flex items-center justify-between text-xs mb-2">
            <span className="font-semibold text-slate-700">Portfolio B weights ({labelB})</span>
            <span className={`font-semibold tabular ${bValid ? "text-emerald-700" : "text-amber-700"}`}>
              Total: {totalB.toFixed(2)}%
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2 max-h-40 overflow-y-auto pr-1">
            {Object.entries(weightsB).map(([tk, val]) => (
              <label key={tk} className="flex items-center justify-between gap-2 rounded-md border border-[var(--border)] px-2.5 py-1.5 text-xs bg-slate-50">
                <span className="font-medium text-slate-700 truncate">{tk.replace(".NS", "")}</span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  step={1}
                  value={Number.isFinite(val) ? val : ""}
                  onChange={(e) =>
                    setWeightsB((prev) => ({ ...prev, [tk]: e.target.value === "" ? NaN : Number(e.target.value) }))
                  }
                  className="w-16 rounded border border-[var(--border)] bg-white px-1.5 py-0.5 text-right tabular text-xs"
                />
              </label>
            ))}
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={loading || !bValid}
            onClick={() => void runCompare()}
            className="inline-flex items-center gap-1.5 rounded-md bg-[#1b64be] hover:bg-[#2374d6] disabled:opacity-50 text-white px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            <GitCompare className="w-3.5 h-3.5" />
            {loading ? "Comparing..." : "Run A vs. B Comparison"}
          </button>
          {result && (
            <button
              type="button"
              onClick={() => void exportCsv()}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-white hover:bg-slate-50 text-[#10203c] px-3.5 py-2 text-xs font-semibold cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              Export Comparison CSV
            </button>
          )}
          {!bValid && <span className="text-xs text-amber-700">Portfolio B weights must total 100.00%.</span>}
        </div>
        {error && <p className="mt-2.5 text-xs text-red-700">{error}</p>}
      </div>

      {result && (
        <>
          {/* Rule-based Risk Intelligence */}
          {result.insights.length > 0 && (
            <div className="card p-4 bg-blue-50/60 border-blue-200/80">
              <div className="text-xs font-bold text-[#10203c] flex items-center gap-1.5 mb-2">
                <Sparkles className="w-3.5 h-3.5 text-[#1b64be]" />
                Rule-Based Risk Intelligence (Computed Deltas — No Forecasts or Advice)
              </div>
              <ul className="space-y-1 text-xs text-slate-800 list-disc pl-4 leading-relaxed">
                {result.insights.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Side-by-side table */}
          <div className="card p-5 overflow-x-auto">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <h3 className="text-sm font-semibold text-[#10203c]">Aligned Metrics Comparison</h3>
              <span className="text-xs text-[var(--muted)] tabular">
                {fmtDate(result.startDate)} → {fmtDate(result.endDate)} ({result.matchedDays.toLocaleString("en-IN")} common days)
              </span>
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Metric</th>
                  <th className="text-right">{result.labelA}</th>
                  <th className="text-right">{result.labelB}</th>
                  <th className="text-right">Delta (B − A)</th>
                </tr>
              </thead>
              <tbody>
                {[
                  { label: "Annualised return (past)", a: fmtPct(result.portfolioA.annualisedReturn, 2), b: fmtPct(result.portfolioB.annualisedReturn, 2), d: fmtPct(result.deltaBMinusA.annualisedReturn, 2, true), goodUp: true, raw: result.deltaBMinusA.annualisedReturn },
                  { label: "Annualised volatility", a: fmtPct(result.portfolioA.annualisedVolatility, 2), b: fmtPct(result.portfolioB.annualisedVolatility, 2), d: fmtPct(result.deltaBMinusA.annualisedVolatility, 2, true), goodUp: false, raw: result.deltaBMinusA.annualisedVolatility },
                  { label: "Maximum drawdown", a: fmtPct(result.portfolioA.maxDrawdown, 2), b: fmtPct(result.portfolioB.maxDrawdown, 2), d: fmtPct(result.deltaBMinusA.maxDrawdown, 2, true), goodUp: true, raw: result.deltaBMinusA.maxDrawdown },
                  { label: "Sharpe ratio", a: fmtRatio(result.portfolioA.sharpe), b: fmtRatio(result.portfolioB.sharpe), d: result.deltaBMinusA.sharpe !== null ? `${result.deltaBMinusA.sharpe >= 0 ? "+" : ""}${result.deltaBMinusA.sharpe.toFixed(2)}` : "—", goodUp: true, raw: result.deltaBMinusA.sharpe },
                  { label: "99% 1d Historical VaR", a: `${fmtPct(result.portfolioA.var99, 2)} (${fmtInr(result.portfolioA.var99Inr)})`, b: `${fmtPct(result.portfolioB.var99, 2)} (${fmtInr(result.portfolioB.var99Inr)})`, d: result.deltaBMinusA.var99Inr !== null ? `${result.deltaBMinusA.var99Inr >= 0 ? "+" : ""}${fmtInr(result.deltaBMinusA.var99Inr)}` : "—", goodUp: false, raw: result.deltaBMinusA.var99Inr },
                  { label: "99% 1d Historical ES", a: `${fmtPct(result.portfolioA.es99, 2)} (${fmtInr(result.portfolioA.es99Inr)})`, b: `${fmtPct(result.portfolioB.es99, 2)} (${fmtInr(result.portfolioB.es99Inr)})`, d: result.deltaBMinusA.es99Inr !== null ? `${result.deltaBMinusA.es99Inr >= 0 ? "+" : ""}${fmtInr(result.deltaBMinusA.es99Inr)}` : "—", goodUp: false, raw: result.deltaBMinusA.es99Inr },
                  { label: "99% 1d FHS VaR", a: `${fmtPct(result.portfolioA.var99Fhs, 2)} (${fmtInr(result.portfolioA.var99FhsInr)})`, b: `${fmtPct(result.portfolioB.var99Fhs, 2)} (${fmtInr(result.portfolioB.var99FhsInr)})`, d: result.deltaBMinusA.var99FhsInr !== null ? `${result.deltaBMinusA.var99FhsInr >= 0 ? "+" : ""}${fmtInr(result.deltaBMinusA.var99FhsInr)}` : "—", goodUp: false, raw: result.deltaBMinusA.var99FhsInr },
                  { label: "Concentration HHI (Eff. N)", a: `${result.portfolioA.hhiWeight?.toFixed(2) ?? "—"} (${result.portfolioA.effectiveNWeight?.toFixed(1) ?? "—"})`, b: `${result.portfolioB.hhiWeight?.toFixed(2) ?? "—"} (${result.portfolioB.effectiveNWeight?.toFixed(1) ?? "—"})`, d: result.deltaBMinusA.hhiWeight !== null ? `${result.deltaBMinusA.hhiWeight >= 0 ? "+" : ""}${result.deltaBMinusA.hhiWeight.toFixed(2)}` : "—", goodUp: false, raw: result.deltaBMinusA.hhiWeight },
                  { label: "Beta vs. NIFTYBEES proxy", a: fmtRatio(result.portfolioA.beta), b: fmtRatio(result.portfolioB.beta), d: result.deltaBMinusA.beta !== null ? `${result.deltaBMinusA.beta >= 0 ? "+" : ""}${result.deltaBMinusA.beta.toFixed(2)}` : "—", goodUp: false, raw: null },
                  { label: "Tracking error (ann.)", a: fmtPct(result.portfolioA.trackingError, 2), b: fmtPct(result.portfolioB.trackingError, 2), d: fmtPct(result.deltaBMinusA.trackingError, 2, true), goodUp: false, raw: null },
                ].map((row) => {
                  let cls = "text-slate-700";
                  if (row.raw !== null && Math.abs(row.raw) > 1e-6) {
                    const improved = row.goodUp ? row.raw > 0 : row.raw < 0;
                    cls = improved ? "text-emerald-700 font-semibold" : "text-red-700 font-semibold";
                  }
                  return (
                    <tr key={row.label}>
                      <td className="font-medium text-slate-900">{row.label}</td>
                      <td className="text-right whitespace-nowrap">{row.a}</td>
                      <td className="text-right whitespace-nowrap">{row.b}</td>
                      <td className={`text-right whitespace-nowrap ${cls}`}>{row.d}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Aligned growth chart */}
          <div className="card p-5">
            <h3 className="text-sm font-semibold text-[#10203c]">Aligned Cumulative Growth (INR 100 on {fmtDate(result.startDate)})</h3>
            <div className="h-[300px] mt-3">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={result.series} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                  <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={42} tick={{ fontSize: 11, fill: "#5a6b84" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#5a6b84" }} width={50} />
                  <Tooltip labelFormatter={(l) => fmtDate(String(l))} formatter={(v: number) => `INR ${v.toFixed(1)}`} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line type="monotone" dataKey="portfolioA" name={result.labelA} stroke="#10203c" strokeWidth={2.4} dot={false} />
                  <Line type="monotone" dataKey="portfolioB" name={result.labelB} stroke="#1b64be" strokeWidth={2.2} strokeDasharray="5 3" dot={false} />
                  {result.series.some((p) => p.benchmark !== undefined) && (
                    <Line type="monotone" dataKey="benchmark" name="NIFTYBEES proxy" stroke="#64748b" strokeWidth={1.5} dot={false} />
                  )}
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
