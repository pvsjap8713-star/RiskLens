"use client";

import { useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Play, ShieldCheck } from "lucide-react";
import type { BacktestPayload, PortfolioPayload } from "@/lib/types";
import {
  CHART_AXIS,
  CHART_GRID,
  MODEL_COLORS,
  MODEL_DASH,
  fmtP,
  fmtPct,
  shortDateAxis,
  verdict,
} from "@/lib/format";
import { ChartTooltip } from "./ui/ChartTooltip";
import { MetricHelp } from "./ui/MetricHelp";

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
  const timeline = (backtest?.timelines[conf] ?? []).filter(
    (_, i, arr) => i % 2 === 0 || i === arr.length - 1,
  );
  const excPoints = (backtest?.timelines[conf] ?? []).filter(
    (pt) => pt.Historical_exc || pt.Normal_exc || pt.EWMA_exc || pt.FHS_exc,
  );

  return (
    <div className="space-y-5">
      {/* Model Validation Header & Isolation Banner */}
      <div
        className={`card p-4 border-l-[3px] flex flex-wrap items-center justify-between gap-3 ${
          isDefault ? "border-l-[var(--accent)]" : "border-l-[var(--warn)]"
        }`}
      >
        <div className="flex items-start gap-3">
          <ShieldCheck
            className={`w-5 h-5 shrink-0 mt-0.5 ${isDefault ? "text-[var(--accent)]" : "text-[var(--warn)]"}`}
          />
          <div>
            <h2 className="text-[14px] font-semibold text-[var(--navy)]">
              {backtest
                ? backtest.isBaseline
                  ? "Stage 4 Baseline Scorecard — Original 5-Asset Portfolio"
                  : backtest.label
                : "Custom Portfolio — Backtest Not Run Yet"}
            </h2>
            <p className="text-[12px] text-[var(--muted)] mt-0.5 leading-relaxed">
              {isDefault
                ? "Verified Stage 4 baseline sample. A model not being rejected does not prove it is accurate."
                : "The original 5-asset baseline never validates a custom portfolio. Run a dedicated backtest on this portfolio's own return history."}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onRunBacktest}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-[5px] bg-[var(--navy)] hover:bg-[var(--navy-muted)] disabled:opacity-50 text-white px-3.5 py-2 text-xs font-semibold cursor-pointer transition"
        >
          <Play className="w-3.5 h-3.5 fill-current" />
          {loading ? "Running tests…" : backtest ? "Re-run backtest" : "Run backtest"}
        </button>
      </div>

      {error && (
        <div className="card p-3.5 bg-[var(--bad-soft)] border-[#e9c5c7] text-xs text-[var(--bad)]">{error}</div>
      )}

      {!backtest && !loading && (
        <div className="card p-10 text-center text-sm text-[var(--muted)]">
          Click <strong>Run backtest</strong> to compute Kupiec POF, exact binomial, Christoffersen independence,
          Basel 250-day Traffic Light, and Acerbi–Szekely Expected Shortfall tests for this exact portfolio.
        </div>
      )}

      {backtest && (
        <>
          {/* Scorecard: Unconditional Coverage */}
          <div className="card overflow-hidden">
            <div className="px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-[14px] font-semibold text-[var(--navy)] inline-flex items-center gap-1.5">
                  Unconditional Coverage Scorecard (Kupiec LR &amp; Exact Binomial)
                  <MetricHelp
                    title="Kupiec Proportion of Failures Test"
                    body="Tests whether the observed VaR exception rate matches the nominal target (e.g., 1% at 99% confidence). Exact binomial p-values avoid χ² errors on small counts."
                  />
                </h3>
                <p className="text-[12px] text-[var(--muted)] mt-0.5">
                  Significance level α = <span className="num">{backtest.significance}</span> · Non-rejection indicates insufficient evidence against the model, not proof of accuracy
                </p>
              </div>
              <div role="group" aria-label="Chart confidence level" className="inline-flex rounded-[5px] border border-[var(--border)] p-0.5 bg-[var(--surface-subtle)]">
                {(["99", "95"] as const).map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setConf(c)}
                    className={`num px-3 py-1 rounded-[4px] text-xs font-medium transition cursor-pointer ${
                      conf === c ? "bg-[var(--navy)] text-white" : "text-[var(--text-secondary)] hover:text-[var(--navy)]"
                    }`}
                  >
                    {c}%
                  </button>
                ))}
              </div>
            </div>
            <div className="overflow-x-auto">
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
                    <th>Result</th>
                  </tr>
                </thead>
                <tbody>
                  {backtest.results.map((r) => {
                    const v = verdict(r.kupiec_p, backtest.significance);
                    return (
                      <tr key={`${r.confidence}-${r.window}-${r.model}`}>
                        <td className="num">{Math.round(r.confidence * 100)}%</td>
                        <td className="num">{r.window}d</td>
                        <td className="font-medium text-[var(--navy)]">{r.model}</td>
                        <td className="text-right num">{r.days}</td>
                        <td className="text-right num">{r.expected.toFixed(1)}</td>
                        <td className="text-right num font-semibold text-[var(--navy)]">{r.exceptions}</td>
                        <td className="text-right num">{fmtPct(r.rate, 2)}</td>
                        <td className="text-right num">{r.kupiec_lr.toFixed(2)}</td>
                        <td className="text-right num">{fmtP(r.kupiec_p)}</td>
                        <td className="text-right num">{fmtP(r.binomial_p)}</td>
                        <td>
                          <span className={`tag ${v.cls}`}>
                            <span aria-hidden="true">{v.symbol}</span>
                            {v.label}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Basel Traffic Light + Acerbi-Szekely ES */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
            <div className="card overflow-hidden xl:col-span-4">
              <div className="px-5 py-4 border-b border-[var(--border)]">
                <h3 className="text-[14px] font-semibold text-[var(--navy)] inline-flex items-center gap-1.5">
                  Basel 250-Day Traffic Light
                  <MetricHelp
                    title="Basel Traffic Light (99% VaR)"
                    body="Regulatory 250-trading-day exception count zones: 0–4 Green (3.00×), 5–9 Yellow (3.40×–3.85×), 10+ Red (4.00×)."
                  />
                </h3>
                <p className="text-[11.5px] text-[var(--muted)] mt-0.5">0–4 Green · 5–9 Yellow · 10+ Red</p>
              </div>
              <div className="overflow-x-auto">
                <table className="data-table">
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
                          ? "bg-[var(--good-soft)] text-[var(--good)] border border-[#bfdfd6]"
                          : b.zone === "Yellow"
                          ? "bg-[var(--warn-soft)] text-[var(--warn)] border border-[#e7cfa0]"
                          : "bg-[var(--bad-soft)] text-[var(--bad)] border border-[#e9c5c7]";
                      return (
                        <tr key={b.model}>
                          <td className="font-medium text-[var(--navy)]">{b.model}</td>
                          <td className="text-right num font-semibold">{b.exceptions}</td>
                          <td>
                            <span className={`tag ${cls}`}>{b.zone}</span>
                          </td>
                          <td className="text-right num">{b.multiplier ? `${b.multiplier.toFixed(2)}×` : "—"}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card overflow-hidden xl:col-span-8">
              <div className="px-5 py-4 border-b border-[var(--border)]">
                <h3 className="text-[14px] font-semibold text-[var(--navy)] inline-flex items-center gap-1.5">
                  Expected Shortfall Backtest (Acerbi–Szekely Z1 / Z2)
                  <MetricHelp
                    title="Acerbi–Szekely ES Diagnostics"
                    body="Z1 evaluates severity conditional on exceptions. Z2 evaluates frequency and severity jointly. Values near 0 indicate calibration; negative values indicate understated tail risk."
                  />
                </h3>
                <p className="text-[11.5px] text-[var(--muted)] mt-0.5">
                  Showing <span className="num">{conf}%</span> confidence · Normal 5% ref is an asymptotic lower bound
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="data-table">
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
                            <td className="num">{Math.round(r.confidence * 100)}%</td>
                            <td className="num">{r.window}d</td>
                            <td className="font-medium text-[var(--navy)]">{r.model}</td>
                            <td className="text-right num">{r.mean_loss_over_es ? `${r.mean_loss_over_es.toFixed(2)}×` : "—"}</td>
                            <td className="text-right num">{r.max_loss_over_es ? `${r.max_loss_over_es.toFixed(2)}×` : "—"}</td>
                            <td className="text-right num">{r.z1 !== null ? r.z1.toFixed(2) : "—"}</td>
                            <td className="text-right num font-semibold">{r.z2 !== null ? r.z2.toFixed(2) : "—"}</td>
                            <td>
                              <span
                                className={`tag ${
                                  below
                                    ? "bg-[var(--bad-soft)] text-[var(--bad)] border border-[#e9c5c7]"
                                    : "bg-[var(--good-soft)] text-[var(--good)] border border-[#bfdfd6]"
                                }`}
                              >
                                <span aria-hidden="true">{below ? "!" : "✓"}</span>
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
          </div>

          {/* Exceptions timeline chart */}
          <div className="card p-5">
            <h3 className="text-[14px] font-semibold text-[var(--navy)]">
              Daily Loss vs. {conf}% VaR Forecasts ({backtest.window}d window)
            </h3>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Positive values represent realised daily losses. Peaks above a model curve mark exceptions (<span className="num">{excPoints.length}</span> exception days across models).
            </p>
            <div className="h-[300px] mt-3">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={timeline} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={CHART_GRID} vertical={false} />
                  <XAxis dataKey="date" tickFormatter={shortDateAxis} minTickGap={44} tick={{ fontSize: 11, fill: CHART_AXIS }} axisLine={{ stroke: CHART_GRID }} tickLine={false} />
                  <YAxis tickFormatter={(v) => `${(v * 100).toFixed(1)}%`} tick={{ fontSize: 11, fill: CHART_AXIS }} width={48} axisLine={false} tickLine={false} />
                  <Tooltip content={<ChartTooltip valueFormatter={(v) => fmtPct(v, 2)} />} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Area type="monotone" dataKey="loss" name="Actual loss" fill="#cbd5e1" fillOpacity={0.35} stroke="#94a3b8" strokeWidth={0.8} />
                  {Object.entries(MODEL_COLORS).map(([model, color]) => (
                    <Line
                      key={model}
                      type="monotone"
                      dataKey={`${model}_var`}
                      name={`${model} VaR`}
                      stroke={color}
                      strokeDasharray={MODEL_DASH[model]}
                      dot={false}
                      strokeWidth={1.6}
                    />
                  ))}
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Christoffersen independence & conditional coverage */}
          <div className="card overflow-hidden">
            <div className="px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-[14px] font-semibold text-[var(--navy)] inline-flex items-center gap-1.5">
                  Christoffersen Independence &amp; Conditional Coverage
                  <MetricHelp
                    title="Exception Clustering Test"
                    body="Checks whether VaR breaches cluster back-to-back instead of occurring independently. Uses 5,000 simulations for small-sample reliability."
                  />
                </h3>
                <p className="text-[12px] text-[var(--muted)] mt-0.5">
                  5,000 simulated draws used where textbook χ² can be unreliable on sparse counts
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowChiSq((s) => !s)}
                className="text-xs font-medium text-[var(--accent)] hover:underline cursor-pointer"
              >
                {showChiSq ? "Hide textbook χ² columns" : "Compare textbook χ² vs. simulated"}
              </button>
            </div>
            <div className="overflow-x-auto">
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
                    <th>Result</th>
                  </tr>
                </thead>
                <tbody>
                  {backtest.results.map((r) => {
                    const v = verdict(r.conditional_p_simulated, backtest.significance);
                    return (
                      <tr key={`cc-${r.confidence}-${r.window}-${r.model}`}>
                        <td className="num">{Math.round(r.confidence * 100)}%</td>
                        <td className="num">{r.window}d</td>
                        <td className="font-medium text-[var(--navy)]">{r.model}</td>
                        <td className="text-right num">{r.pairs}</td>
                        <td className="text-right num">{fmtPct(r.rate_after_quiet_day, 1)}</td>
                        <td className="text-right num">{fmtPct(r.rate_after_exception, 1)}</td>
                        {showChiSq && <td className="text-right num">{fmtP(r.independence_p)}</td>}
                        <td className="text-right num">{fmtP(r.independence_p_simulated)}</td>
                        {showChiSq && <td className="text-right num">{fmtP(r.conditional_p)}</td>}
                        <td className="text-right num">{fmtP(r.conditional_p_simulated)}</td>
                        <td>
                          <span className={`tag ${v.cls}`}>
                            <span aria-hidden="true">{v.symbol}</span>
                            {v.label}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card p-4 bg-[var(--surface-subtle)] text-xs text-[var(--text-secondary)] leading-relaxed">
            <strong>Statistical power &amp; selection bias:</strong> At 99% confidence, small samples have limited power to detect understated risk models. Choosing portfolios after inspecting historical performance introduces selection bias, and passing a VaR exception-count test never validates Expected Shortfall by itself.
          </div>
        </>
      )}
    </div>
  );
}
