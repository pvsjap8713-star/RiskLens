"use client";

import { useState } from "react";
import { LineChart, Line, ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, ComposedChart, Area } from "recharts";
import { ShieldAlert, Play } from "lucide-react";
import type { BacktestPayload, PortfolioPayload } from "@/lib/types";
import { MODEL_COLORS, fmtDate, fmtP, fmtPct, shortDateAxis, verdict } from "@/lib/format";

interface BacktestTabProps {
  data: PortfolioPayload;
  backtest: BacktestPayload | null;
  loading: boolean;
  error: string | null;
  onRunBacktest: () => void;
}

export function BacktestTab({ data, backtest, loading, error, onRunBacktest }: BacktestTabProps) {
  const [conf, setConf] = useState<"99" | "95">("99");
  const [showChiSq, setShowChiSq] = useState(false);

  const isDefault = data.meta.isDefaultPortfolio;
  const confNum = Number(conf) / 100;
  const timeline = (backtest?.timelines[conf] ?? []).filter((_, i, arr) => i % 2 === 0 || i === arr.length - 1);

  const excPoints = (backtest?.timelines[conf] ?? [])
    .filter((pt) => pt.Historical_exc || pt.Normal_exc || pt.EWMA_exc || pt.FHS_exc)
    .map((pt) => ({ date: String(pt.date), loss: Number(pt.loss) }));

  return (
    <div className="space-y-5">
      {/* Strict separation banner */}
      <div
        className={`card p-4 border-l-4 flex flex-wrap items-center justify-between gap-3 ${
          isDefault ? "border-l-[#1b64be]" : "border-l-amber-500"
        }`}
      >
        <div className="flex items-start gap-3">
          <ShieldAlert className={`w-5 h-5 shrink-0 mt-0.5 ${isDefault ? "text-[#1b64be]" : "text-amber-600"}`} />
          <div>
            <div className="text-sm font-semibold text-[#10203c]">
              {backtest
                ? backtest.isBaseline
                  ? "Stage 4 Baseline Backtest — Original 5-Asset Portfolio"
                  : backtest.label
                : "Custom Portfolio — Backtest Not Run Yet"}
            </div>
            <p className="text-xs text-[var(--muted)] mt-0.5 leading-relaxed">
              {isDefault
                ? "Matches the saved Stage 4 baseline (1,725+ common forecasts). Not rejected does NOT prove a model is accurate."
                : "The original 5-asset baseline NEVER validates a custom portfolio. Run a dedicated backtest on this portfolio's own return history."}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onRunBacktest}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-md bg-[#10203c] hover:bg-[#1b3158] disabled:opacity-50 text-white px-3.5 py-2 text-xs font-semibold cursor-pointer"
        >
          <Play className="w-3.5 h-3.5 fill-current" />
          {loading ? "Running tests..." : backtest ? "Re-run backtest" : "Run backtest"}
        </button>
      </div>

      {error && (
        <div className="card p-3.5 bg-red-50 border-red-200 text-xs text-red-700">{error}</div>
      )}

      {!backtest && !loading && (
        <div className="card p-8 text-center text-sm text-[var(--muted)]">
          Click <strong>Run backtest</strong> above to execute Kupiec, exact binomial, Christoffersen, Basel Traffic Light,
          and Acerbi–Szekely ES tests for this exact portfolio.
        </div>
      )}

      {backtest && (
        <>
          {/* Kupiec + Exact Binomial Coverage Table */}
          <div className="card p-5 overflow-x-auto">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h3 className="text-sm font-semibold text-[#10203c]">Unconditional Coverage (Kupiec LR &amp; Exact Binomial)</h3>
                <p className="text-xs text-[var(--muted)]">Significance level α = {backtest.significance}</p>
              </div>
              <div className="inline-flex rounded-md border border-[var(--border)] p-0.5 bg-slate-50">
                {(["99", "95"] as const).map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setConf(c)}
                    className={`px-3 py-1 rounded text-xs font-semibold ${
                      conf === c ? "bg-[#10203c] text-white" : "text-slate-600"
                    }`}
                  >
                    {c}%
                  </button>
                ))}
              </div>
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Conf.</th>
                  <th>Win.</th>
                  <th>Model</th>
                  <th className="text-right">Days</th>
                  <th className="text-right">Exp.</th>
                  <th className="text-right">Actual</th>
                  <th className="text-right">Rate</th>
                  <th className="text-right">LR</th>
                  <th className="text-right">Kupiec p</th>
                  <th className="text-right">Binom p</th>
                  <th>Verdict</th>
                </tr>
              </thead>
              <tbody>
                {backtest.results.map((r) => {
                  const v = verdict(r.kupiec_p, backtest.significance);
                  return (
                    <tr key={`${r.confidence}-${r.window}-${r.model}`}>
                      <td>{Math.round(r.confidence * 100)}%</td>
                      <td>{r.window}d</td>
                      <td className="font-medium text-slate-900">{r.model}</td>
                      <td className="text-right">{r.days}</td>
                      <td className="text-right">{r.expected.toFixed(1)}</td>
                      <td className="text-right font-semibold">{r.exceptions}</td>
                      <td className="text-right">{fmtPct(r.rate, 2)}</td>
                      <td className="text-right">{r.kupiec_lr.toFixed(2)}</td>
                      <td className="text-right">{fmtP(r.kupiec_p)}</td>
                      <td className="text-right">{fmtP(r.binomial_p)}</td>
                      <td>
                        <span className={`inline-block rounded-full px-2 py-0.5 text-[10.5px] font-semibold ${v.cls}`}>
                          {v.label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Basel Traffic Light + Acerbi-Szekely ES */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
            <div className="card p-5 xl:col-span-4 overflow-x-auto">
              <h3 className="text-sm font-semibold text-[#10203c]">Basel 250-Day Traffic Light (99% VaR)</h3>
              <p className="text-xs text-[var(--muted)] mt-0.5">0–4 Green (3.00×) · 5–9 Yellow · 10+ Red (4.00×)</p>
              <table className="data-table mt-3">
                <thead>
                  <tr>
                    <th>Model</th>
                    <th className="text-right">Exc.</th>
                    <th>Zone</th>
                    <th className="text-right">Mult.</th>
                  </tr>
                </thead>
                <tbody>
                  {backtest.basel.map((b) => {
                    const cls =
                      b.zone === "Green"
                        ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                        : b.zone === "Yellow"
                        ? "bg-amber-50 text-amber-800 border border-amber-200"
                        : "bg-red-50 text-red-700 border border-red-200";
                    return (
                      <tr key={b.model}>
                        <td className="font-medium text-slate-900">{b.model}</td>
                        <td className="text-right font-semibold">{b.exceptions}</td>
                        <td>
                          <span className={`inline-block rounded-full px-2 py-0.5 text-[10.5px] font-semibold ${cls}`}>
                            {b.zone}
                          </span>
                        </td>
                        <td className="text-right">{b.multiplier ? `${b.multiplier.toFixed(2)}×` : "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="card p-5 xl:col-span-8 overflow-x-auto">
              <h3 className="text-sm font-semibold text-[#10203c]">Expected Shortfall Backtest (Acerbi–Szekely Z1 / Z2)</h3>
              <p className="text-xs text-[var(--muted)] mt-0.5">
                Z2 tests count + tail severity jointly; Normal 5% ref is an asymptotic lower bound
              </p>
              <table className="data-table mt-3">
                <thead>
                  <tr>
                    <th>Conf.</th>
                    <th>Win.</th>
                    <th>Model</th>
                    <th className="text-right">Mean L/ES</th>
                    <th className="text-right">Max L/ES</th>
                    <th className="text-right">Z1</th>
                    <th className="text-right">Z2</th>
                    <th>Signal</th>
                  </tr>
                </thead>
                <tbody>
                  {backtest.esBacktest
                    .filter((r) => Math.abs(r.confidence - confNum) < 1e-6)
                    .map((r) => {
                      const below = r.z2 !== null && r.z2 < r.normal_ref_5pct;
                      return (
                        <tr key={`${r.confidence}-${r.window}-${r.model}`}>
                          <td>{Math.round(r.confidence * 100)}%</td>
                          <td>{r.window}d</td>
                          <td className="font-medium text-slate-900">{r.model}</td>
                          <td className="text-right">{r.mean_loss_over_es ? `${r.mean_loss_over_es.toFixed(2)}×` : "—"}</td>
                          <td className="text-right">{r.max_loss_over_es ? `${r.max_loss_over_es.toFixed(2)}×` : "—"}</td>
                          <td className="text-right">{r.z1 !== null ? r.z1.toFixed(2) : "—"}</td>
                          <td className="text-right font-semibold">{r.z2 !== null ? r.z2.toFixed(2) : "—"}</td>
                          <td>
                            <span
                              className={`inline-block rounded-full px-2 py-0.5 text-[10.5px] font-semibold ${
                                below ? "bg-red-50 text-red-700 border border-red-200" : "bg-emerald-50 text-emerald-700 border border-emerald-200"
                              }`}
                            >
                              {below ? "Below ref" : "Within ref"}
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Exceptions timeline chart */}
          <div className="card p-5">
            <h3 className="text-sm font-semibold text-[#10203c]">
              Daily Loss vs. {conf}% VaR Forecasts ({backtest.window}d window)
            </h3>
            <p className="text-xs text-[var(--muted)] mt-0.5">
              Positive values = realised daily loss. Peaks above a model line are VaR exceptions. ({excPoints.length} exception days across models)
            </p>
            <div className="h-[300px] mt-3">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={timeline} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e8edf4" />
                  <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={42} tick={{ fontSize: 11, fill: "#5a6b84" }} />
                  <YAxis tickFormatter={(v) => `${(v * 100).toFixed(1)}%`} tick={{ fontSize: 11, fill: "#5a6b84" }} width={48} />
                  <Tooltip labelFormatter={(l) => fmtDate(String(l))} formatter={(v: number) => fmtPct(v, 2)} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Area type="monotone" dataKey="loss" name="Actual loss" fill="#cbd5e1" fillOpacity={0.4} stroke="#94a3b8" strokeWidth={0.8} />
                  {Object.entries(MODEL_COLORS).map(([model, color]) => (
                    <Line key={model} type="monotone" dataKey={`${model}_var`} name={`${model} VaR`} stroke={color} dot={false} strokeWidth={1.6} />
                  ))}
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Christoffersen independence & conditional coverage */}
          <div className="card p-5 overflow-x-auto">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h3 className="text-sm font-semibold text-[#10203c]">Christoffersen Independence &amp; Conditional Coverage</h3>
                <p className="text-xs text-[var(--muted)]">Uses 5,000 simulated draws because textbook χ² can misfire on tiny counts</p>
              </div>
              <button
                type="button"
                onClick={() => setShowChiSq((s) => !s)}
                className="text-xs font-medium text-[#1b64be] hover:underline"
              >
                {showChiSq ? "Hide textbook χ² columns" : "Compare textbook χ² vs. simulated"}
              </button>
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Conf.</th>
                  <th>Win.</th>
                  <th>Model</th>
                  <th className="text-right">Pairs</th>
                  <th className="text-right">After quiet</th>
                  <th className="text-right">After exc.</th>
                  {showChiSq && <th className="text-right">Indep. χ²</th>}
                  <th className="text-right">Indep. sim</th>
                  {showChiSq && <th className="text-right">CC χ²</th>}
                  <th className="text-right">CC sim</th>
                  <th>Verdict</th>
                </tr>
              </thead>
              <tbody>
                {backtest.results.map((r) => {
                  const v = verdict(r.conditional_p_simulated, backtest.significance);
                  return (
                    <tr key={`cc-${r.confidence}-${r.window}-${r.model}`}>
                      <td>{Math.round(r.confidence * 100)}%</td>
                      <td>{r.window}d</td>
                      <td className="font-medium text-slate-900">{r.model}</td>
                      <td className="text-right">{r.pairs}</td>
                      <td className="text-right">{fmtPct(r.rate_after_quiet_day, 1)}</td>
                      <td className="text-right">{fmtPct(r.rate_after_exception, 1)}</td>
                      {showChiSq && <td className="text-right">{fmtP(r.independence_p)}</td>}
                      <td className="text-right">{fmtP(r.independence_p_simulated)}</td>
                      {showChiSq && <td className="text-right">{fmtP(r.conditional_p)}</td>}
                      <td className="text-right">{fmtP(r.conditional_p_simulated)}</td>
                      <td>
                        <span className={`inline-block rounded-full px-2 py-0.5 text-[10.5px] font-semibold ${v.cls}`}>
                          {v.label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Keep honest statistical power note */}
          <div className="card p-4 bg-slate-50 text-xs text-slate-700 leading-relaxed">
            <strong>Statistical power &amp; bias warnings:</strong> At 99% confidence, small samples have limited power to
            catch understated risk models. Selecting portfolios after observing historical performance creates selection
            bias, and passing a VaR exception-count test never validates Expected Shortfall by itself.
          </div>
        </>
      )}
    </div>
  );
}
