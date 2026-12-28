"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { ArrowUpRight, Compass, Download, RefreshCw } from "lucide-react";
import type { FrontierPayload, FrontierPoint, PortfolioMode, PortfolioPayload } from "@/lib/types";
import { CHART_AXIS, CHART_GRID, fmtDate, fmtPct, fmtRatio } from "@/lib/format";
import { MetricHelp } from "./ui/MetricHelp";
import type { ToastMessage } from "./ui/Toast";

interface FrontierTabProps {
  data: PortfolioPayload;
  appliedMode: PortfolioMode;
  appliedWeightsPct: Record<string, number>;
  appliedAmountsInr: Record<string, number>;
  appliedPortfolioValue: number;
  appliedRf: number;
  onLoadDraftWeights: (weightsPct: Record<string, number>, label: string) => void;
  onNotify?: (kind: ToastMessage["kind"], text: string) => void;
}

const CAP_OPTIONS = [
  { value: 1.0, label: "No cap" },
  { value: 0.5, label: "50%" },
  { value: 0.4, label: "40%" },
  { value: 0.3, label: "30%" },
  { value: 0.25, label: "25%" },
];

interface ChartDatum {
  x: number; // volatility %
  y: number; // return %
  name: string;
  sharpe: number | null;
  kind: "cloud" | "frontier" | "cal" | "asset" | "active" | "gmv" | "sharpe";
}

function FrontierTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload?: ChartDatum }[];
}) {
  if (!active || !payload || payload.length === 0) return null;
  const pt = payload[0]?.payload;
  if (!pt || pt.kind === "cal") return null;
  return (
    <div className="rounded-[6px] border border-[var(--border-strong)] bg-white px-3 py-2 shadow-sm text-xs">
      <div className="font-semibold text-[var(--navy)] border-b border-[#eceae3] pb-1 mb-1.5">
        {pt.name}
      </div>
      <div className="space-y-1">
        <div className="flex items-center justify-between gap-4">
          <span className="text-[var(--muted)]">Ann. mean return</span>
          <span className="num font-medium text-[var(--text)]">{pt.y.toFixed(2)}%</span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-[var(--muted)]">Ann. volatility</span>
          <span className="num font-medium text-[var(--text)]">{pt.x.toFixed(2)}%</span>
        </div>
        {pt.sharpe !== null && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-[var(--muted)]">Sharpe ratio</span>
            <span className="num font-medium text-[var(--accent)]">{pt.sharpe.toFixed(2)}</span>
          </div>
        )}
      </div>
    </div>
  );
}

function weightsToExact100Pct(weights: Record<string, number>, maxWeight = 1.0): Record<string, number> {
  const entries = Object.entries(weights);
  const out: Record<string, number> = {};
  let running = 0;
  let adjustKey = "";
  let adjustVal = -1;
  let fallbackKey = entries[0]?.[0] ?? "";
  let fallbackVal = -1;
  entries.forEach(([k, v]) => {
    const pct = Math.round(v * 10000) / 100;
    out[k] = pct;
    running += pct;
    if (v > fallbackVal) {
      fallbackVal = v;
      fallbackKey = k;
    }
    // Prefer adjusting a non-capped holding so capped weights remain cleanly at maxWeight%.
    if (v > 0.001 && v < maxWeight - 0.002 && v > adjustVal) {
      adjustVal = v;
      adjustKey = k;
    }
  });
  const targetKey = adjustKey || fallbackKey;
  if (targetKey) {
    out[targetKey] = Math.round((out[targetKey] + (100 - running)) * 100) / 100;
  }
  return out;
}

export function FrontierTab({
  data,
  appliedMode,
  appliedWeightsPct,
  appliedAmountsInr,
  appliedPortfolioValue,
  appliedRf,
  onLoadDraftWeights,
  onNotify,
}: FrontierTabProps) {
  const [maxWeight, setMaxWeight] = useState<number>(1.0);
  const [showCAL, setShowCAL] = useState<boolean>(true);
  const [showAssets, setShowAssets] = useState<boolean>(true);
  const [frontier, setFrontier] = useState<FrontierPayload | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const nHoldings = data.holdings.length;
  const activeKey = useMemo(
    () =>
      JSON.stringify({
        m: appliedMode,
        w: appliedMode === "percent" ? appliedWeightsPct : appliedAmountsInr,
        pv: appliedPortfolioValue,
        rf: appliedRf,
        mw: maxWeight,
      }),
    [appliedMode, appliedWeightsPct, appliedAmountsInr, appliedPortfolioValue, appliedRf, maxWeight],
  );

  const loadFrontier = useCallback(async () => {
    if (nHoldings < 2) {
      setFrontier(null);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const portfolio =
        appliedMode === "amount"
          ? { mode: "amount" as const, amounts: appliedAmountsInr, riskFreeRate: appliedRf }
          : {
              mode: "percent" as const,
              weights: appliedWeightsPct,
              portfolioValueInr: appliedPortfolioValue,
              riskFreeRate: appliedRf,
            };
      const res = await fetch("/api/v1/portfolio/frontier", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ portfolio, maxWeight }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Error ${res.status}` }));
        throw new Error(err.detail || "Failed to compute efficient frontier.");
      }
      setFrontier((await res.json()) as FrontierPayload);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to compute efficient frontier.");
    } finally {
      setLoading(false);
    }
  }, [nHoldings, appliedMode, appliedAmountsInr, appliedWeightsPct, appliedPortfolioValue, appliedRf, maxWeight]);

  useEffect(() => {
    void loadFrontier();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeKey]);

  function exportCsv() {
    if (!frontier) return;
    const tickers = frontier.assets.map((a) => a.ticker);
    const header = ["type", "expected_return", "volatility", "sharpe", "hhi", ...tickers].join(",");
    const rows: string[] = [];
    const pushRow = (type: string, pt: FrontierPoint) => {
      rows.push(
        [
          type,
          pt.expectedReturn.toFixed(6),
          pt.volatility.toFixed(6),
          pt.sharpe !== null ? pt.sharpe.toFixed(4) : "",
          pt.hhi.toFixed(6),
          ...tickers.map((t) => (pt.weights[t] ?? 0).toFixed(6)),
        ].join(","),
      );
    };
    pushRow("Active", frontier.active);
    pushRow("MinVariance", frontier.minVariance);
    if (frontier.maxSharpe) pushRow("MaxSharpe", frontier.maxSharpe);
    frontier.frontier.forEach((pt, idx) => pushRow(`Frontier_${idx + 1}`, pt));
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "risklens_efficient_frontier.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    onNotify?.("success", "Efficient frontier CSV downloaded.");
  }

  if (nHoldings < 2) {
    return (
      <div className="card p-10 text-center">
        <Compass className="w-7 h-7 mx-auto text-[var(--muted)]" />
        <h2 className="text-[15px] font-semibold text-[var(--navy)] mt-3">
          Efficient Frontier Needs at Least 2 Holdings
        </h2>
        <p className="text-xs text-[var(--muted)] mt-1.5 max-w-md mx-auto leading-relaxed">
          Mean-variance diversification only exists when combining two or more securities. Add another NSE stock or ETF in the portfolio builder to plot the frontier.
        </p>
      </div>
    );
  }

  const cloudData: ChartDatum[] = (frontier?.randomCloud ?? []).map((p, i) => ({
    x: Number((p.volatility * 100).toFixed(2)),
    y: Number((p.expectedReturn * 100).toFixed(2)),
    name: `Sample portfolio #${i + 1}`,
    sharpe: p.sharpe,
    kind: "cloud",
  }));

  const frontierData: ChartDatum[] = (frontier?.frontier ?? []).map((p, i) => ({
    x: Number((p.volatility * 100).toFixed(2)),
    y: Number((p.expectedReturn * 100).toFixed(2)),
    name: `Efficient point #${i + 1}`,
    sharpe: p.sharpe,
    kind: "frontier",
  }));

  const calData: ChartDatum[] = (frontier?.capitalAllocationLine ?? []).map((p, i) => ({
    x: Number((p.volatility * 100).toFixed(2)),
    y: Number((p.expectedReturn * 100).toFixed(2)),
    name: i === 0 ? "Risk-free rate" : "CAL",
    sharpe: frontier?.maxSharpe?.sharpe ?? null,
    kind: "cal",
  }));

  const assetData: ChartDatum[] = (frontier?.assets ?? []).map((a) => ({
    x: Number((a.volatility * 100).toFixed(2)),
    y: Number((a.expectedReturn * 100).toFixed(2)),
    name: `${a.name} (${a.symbol})`,
    sharpe: a.sharpe,
    kind: "asset",
  }));

  const activeData: ChartDatum[] = frontier
    ? [
        {
          x: Number((frontier.active.volatility * 100).toFixed(2)),
          y: Number((frontier.active.expectedReturn * 100).toFixed(2)),
          name: "Active Portfolio",
          sharpe: frontier.active.sharpe,
          kind: "active",
        },
      ]
    : [];

  const gmvData: ChartDatum[] = frontier
    ? [
        {
          x: Number((frontier.minVariance.volatility * 100).toFixed(2)),
          y: Number((frontier.minVariance.expectedReturn * 100).toFixed(2)),
          name: "Min Variance (GMV)",
          sharpe: frontier.minVariance.sharpe,
          kind: "gmv",
        },
      ]
    : [];

  const sharpeData: ChartDatum[] =
    frontier?.maxSharpe
      ? [
          {
            x: Number((frontier.maxSharpe.volatility * 100).toFixed(2)),
            y: Number((frontier.maxSharpe.expectedReturn * 100).toFixed(2)),
            name: "Max Sharpe (Tangency)",
            sharpe: frontier.maxSharpe.sharpe,
            kind: "sharpe",
          },
        ]
      : [];

  const allX = [
    ...cloudData.map((d) => d.x),
    ...frontierData.map((d) => d.x),
    ...assetData.map((d) => d.x),
    ...(showCAL ? calData.map((d) => d.x) : []),
  ];
  const allY = [
    ...cloudData.map((d) => d.y),
    ...frontierData.map((d) => d.y),
    ...assetData.map((d) => d.y),
    ...(showCAL ? calData.map((d) => d.y) : []),
  ];
  const minX = allX.length ? Math.max(0, Math.floor(Math.min(...allX) - 2)) : 0;
  const maxX = allX.length ? Math.ceil(Math.max(...allX) + 2) : 40;
  const minY = allY.length ? Math.floor(Math.min(...allY) - 2) : 0;
  const maxY = allY.length ? Math.ceil(Math.max(...allY) + 2) : 30;

  return (
    <div className="space-y-5">
      {/* Controls & Header */}
      <div className="card p-5">
        <div className="panel-header">
          <div>
            <h2 className="text-[14px] font-semibold text-[var(--navy)] inline-flex items-center gap-1.5">
              Markowitz Efficient Frontier (Long-Only, Historical)
              <MetricHelp
                title="Mean-Variance Optimisation"
                body="Finds long-only portfolios minimising variance for each target arithmetic mean return using historical sample covariance (252 trading days/yr). Sensitive to historical mean estimation error."
              />
            </h2>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Risk-free rate <span className="num font-medium text-[var(--navy)]">{(appliedRf * 100).toFixed(2)}%</span> p.a.
              {frontier && (
                <>
                  {" "}· {fmtDate(frontier.startDate)} – {fmtDate(frontier.endDate)} (<span className="num">{frontier.tradingDays.toLocaleString("en-IN")}</span> days)
                </>
              )}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="tag bg-[var(--warn-soft)] text-[var(--warn)] border border-[#e6cfa0]">
              In-sample historical · Not a forecast
            </span>
          </div>
        </div>

        <div className="mt-4 pt-3.5 border-t border-[#eceae3] flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11.5px] font-medium text-[var(--muted)]">Max weight / asset:</span>
            <div role="group" aria-label="Maximum weight per asset" className="inline-flex rounded-[5px] border border-[var(--border)] p-0.5 bg-[var(--surface-subtle)]">
              {CAP_OPTIONS.map((opt) => {
                const feasible = opt.value * nHoldings >= 1.0 - 1e-6;
                const active = Math.abs(maxWeight - opt.value) < 1e-6;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    disabled={!feasible || loading}
                    onClick={() => setMaxWeight(opt.value)}
                    title={feasible ? `Cap each holding at ${opt.label}` : `Infeasible for ${nHoldings} holdings`}
                    className={`num px-2.5 py-1 rounded-[4px] text-xs font-medium transition cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed ${
                      active ? "bg-[var(--navy)] text-white" : "text-[var(--text-secondary)] hover:text-[var(--navy)]"
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <label className="inline-flex items-center gap-1.5 text-[var(--text-secondary)] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={showCAL}
                onChange={(e) => setShowCAL(e.target.checked)}
                className="accent-[#1b6b52]"
              />
              CAL line
            </label>
            <label className="inline-flex items-center gap-1.5 text-[var(--text-secondary)] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={showAssets}
                onChange={(e) => setShowAssets(e.target.checked)}
                className="accent-[#1b6b52]"
              />
              Assets
            </label>
            <button
              type="button"
              disabled={loading}
              onClick={() => void loadFrontier()}
              className="inline-flex items-center gap-1.5 rounded-[5px] border border-[var(--border-strong)] bg-white hover:bg-[var(--surface-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--navy)] cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
            {frontier && (
              <button
                type="button"
                onClick={exportCsv}
                className="inline-flex items-center gap-1.5 rounded-[5px] border border-[var(--border-strong)] bg-white hover:bg-[var(--surface-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--navy)] cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                CSV
              </button>
            )}
          </div>
        </div>
      </div>

      {error && (
        <div className="card p-4 bg-[var(--bad-soft)] border-[#e8c4c6] text-xs text-[var(--bad)]">{error}</div>
      )}

      {loading && !frontier && <div className="skeleton h-[420px] w-full" />}

      {frontier && (
        <>
          {/* Summary Strip: Active vs Min Variance vs Max Sharpe */}
          <div className="card overflow-hidden">
            <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-[var(--border)]">
              {/* Active */}
              <div className="p-4 sm:p-5">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-2 text-[12.5px] font-semibold text-[var(--navy)]">
                    <span className="h-2.5 w-2.5 rotate-45 bg-[#1e2421] inline-block" />
                    Active Portfolio
                  </span>
                  <span className="text-[10.5px] text-[var(--muted)]">Current weights</span>
                </div>
                <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                  <div>
                    <div className="text-[10.5px] text-[var(--muted)]">Return</div>
                    <div className="num text-[16px] font-semibold text-[var(--navy)]">{fmtPct(frontier.active.expectedReturn, 1)}</div>
                  </div>
                  <div>
                    <div className="text-[10.5px] text-[var(--muted)]">Volatility</div>
                    <div className="num text-[16px] font-semibold text-[var(--navy)]">{fmtPct(frontier.active.volatility, 1)}</div>
                  </div>
                  <div>
                    <div className="text-[10.5px] text-[var(--muted)]">Sharpe</div>
                    <div className="num text-[16px] font-semibold text-[var(--navy)]">{fmtRatio(frontier.active.sharpe)}</div>
                  </div>
                </div>
                <div className="mt-2.5 text-[11px] text-[var(--muted)]">
                  HHI <span className="num">{frontier.active.hhi.toFixed(2)}</span> · Top: {frontier.active.largestHolding} ({fmtPct(frontier.active.largestWeight, 1)})
                </div>
              </div>

              {/* Global Min Variance */}
              <div className="p-4 sm:p-5 bg-[var(--surface-subtle)]/60">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-2 text-[12.5px] font-semibold text-[var(--navy)]">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#3b6d8c] inline-block" />
                    Min Variance (GMV)
                  </span>
                  <button
                    type="button"
                    onClick={() => onLoadDraftWeights(weightsToExact100Pct(frontier.minVariance.weights, frontier.maxWeight), "Min Variance (GMV)")}
                    className="inline-flex items-center gap-0.5 text-[11px] font-medium text-[#3b6d8c] hover:underline cursor-pointer"
                  >
                    Load draft
                    <ArrowUpRight className="w-3 h-3" />
                  </button>
                </div>
                <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                  <div>
                    <div className="text-[10.5px] text-[var(--muted)]">Return</div>
                    <div className="num text-[16px] font-semibold text-[var(--navy)]">{fmtPct(frontier.minVariance.expectedReturn, 1)}</div>
                  </div>
                  <div>
                    <div className="text-[10.5px] text-[var(--muted)]">Volatility</div>
                    <div className="num text-[16px] font-semibold text-[#3b6d8c]">{fmtPct(frontier.minVariance.volatility, 1)}</div>
                  </div>
                  <div>
                    <div className="text-[10.5px] text-[var(--muted)]">Sharpe</div>
                    <div className="num text-[16px] font-semibold text-[var(--navy)]">{fmtRatio(frontier.minVariance.sharpe)}</div>
                  </div>
                </div>
                <div className="mt-2.5 text-[11px] text-[var(--muted)]">
                  HHI <span className="num">{frontier.minVariance.hhi.toFixed(2)}</span> · Top: {frontier.minVariance.largestHolding} ({fmtPct(frontier.minVariance.largestWeight, 1)})
                </div>
              </div>

              {/* Max Sharpe (Tangency) */}
              <div className="p-4 sm:p-5 bg-[var(--accent-soft)]/70">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-2 text-[12.5px] font-semibold text-[var(--navy)]">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#a9701a] inline-block" />
                    Max Sharpe (Tangency)
                  </span>
                  {frontier.maxSharpe && (
                    <button
                      type="button"
                      onClick={() => onLoadDraftWeights(weightsToExact100Pct(frontier.maxSharpe!.weights, frontier.maxWeight), "Max Sharpe (Tangency)")}
                      className="inline-flex items-center gap-0.5 text-[11px] font-medium text-[var(--accent)] hover:underline cursor-pointer"
                    >
                      Load draft
                      <ArrowUpRight className="w-3 h-3" />
                    </button>
                  )}
                </div>
                {frontier.maxSharpe ? (
                  <>
                    <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                      <div>
                        <div className="text-[10.5px] text-[var(--muted)]">Return</div>
                        <div className="num text-[16px] font-semibold text-[var(--navy)]">{fmtPct(frontier.maxSharpe.expectedReturn, 1)}</div>
                      </div>
                      <div>
                        <div className="text-[10.5px] text-[var(--muted)]">Volatility</div>
                        <div className="num text-[16px] font-semibold text-[var(--navy)]">{fmtPct(frontier.maxSharpe.volatility, 1)}</div>
                      </div>
                      <div>
                        <div className="text-[10.5px] text-[var(--muted)]">Sharpe</div>
                        <div className="num text-[16px] font-semibold text-[#a9701a]">{fmtRatio(frontier.maxSharpe.sharpe)}</div>
                      </div>
                    </div>
                    <div className="mt-2.5 text-[11px] text-[var(--muted)]">
                      HHI <span className="num">{frontier.maxSharpe.hhi.toFixed(2)}</span> · Top: {frontier.maxSharpe.largestHolding} ({fmtPct(frontier.maxSharpe.largestWeight, 1)})
                    </div>
                  </>
                ) : (
                  <p className="mt-3 text-[11.5px] text-[var(--text-secondary)] leading-snug">
                    {frontier.maxSharpeNote}
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* Interactive Scatter Chart */}
          <div className="card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h3 className="text-[14px] font-semibold text-[var(--navy)]">
                  Risk–Return Map (Arithmetic Mean vs. Annualised Volatility)
                </h3>
                <p className="text-[11.5px] text-[var(--muted)] mt-0.5">
                  Hover any point for exact return, volatility, and Sharpe ratio · {frontier.randomCloud.length} random feasible portfolios shown
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[var(--text-secondary)]">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-0.5 w-4 bg-[#1b6b52] inline-block" />
                  Efficient frontier
                </span>
                {showCAL && calData.length === 2 && (
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-0.5 w-4 border-t border-dashed border-[#a9701a] inline-block" />
                    CAL
                  </span>
                )}
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rotate-45 bg-[#1e2421] inline-block" />
                  Active
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#3b6d8c] inline-block" />
                  GMV
                </span>
                {frontier.maxSharpe && (
                  <span className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#a9701a] inline-block" />
                    Max Sharpe
                  </span>
                )}
              </div>
            </div>

            <div className="h-[380px]">
              <ResponsiveContainer width="100%" height="100%">
                <ScatterChart margin={{ top: 14, right: 20, bottom: 20, left: 22 }}>
                  <CartesianGrid stroke={CHART_GRID} />
                  <XAxis
                    type="number"
                    dataKey="x"
                    name="Volatility"
                    domain={[minX, maxX]}
                    tickFormatter={(v) => `${v}%`}
                    tick={{ fontSize: 11, fill: CHART_AXIS }}
                    axisLine={{ stroke: CHART_GRID }}
                    tickLine={false}
                    label={{
                      value: "Annualised Volatility (%)",
                      position: "insideBottom",
                      offset: -10,
                      style: { fontSize: 11, fill: CHART_AXIS },
                    }}
                  />
                  <YAxis
                    type="number"
                    dataKey="y"
                    name="Return"
                    domain={[minY, maxY]}
                    tickFormatter={(v) => `${v}%`}
                    tick={{ fontSize: 11, fill: CHART_AXIS }}
                    axisLine={false}
                    tickLine={false}
                    width={52}
                    label={{
                      value: "Ann. Mean Return (%)",
                      angle: -90,
                      position: "insideLeft",
                      offset: -10,
                      style: { fontSize: 11, fill: CHART_AXIS, textAnchor: "middle" },
                    }}
                  />
                  <ZAxis range={[20, 20]} />
                  <Tooltip content={<FrontierTooltip />} cursor={{ strokeDasharray: "3 3", stroke: "#cbc6bc" }} />

                  {/* Random feasible portfolios */}
                  <Scatter
                    name="Feasible cloud"
                    data={cloudData}
                    fill="#d6d1c6"
                    fillOpacity={0.75}
                    isAnimationActive={false}
                  />

                  {/* Capital Allocation Line */}
                  {showCAL && calData.length === 2 && (
                    <Scatter
                      name="CAL"
                      data={calData}
                      fill="transparent"
                      line={{ stroke: "#a9701a", strokeWidth: 1.5, strokeDasharray: "5 4" }}
                      legendType="none"
                      isAnimationActive={false}
                    />
                  )}

                  {/* Efficient frontier curve */}
                  <Scatter
                    name="Efficient Frontier"
                    data={frontierData}
                    fill="#1b6b52"
                    line={{ stroke: "#1b6b52", strokeWidth: 2.4 }}
                    isAnimationActive={false}
                  />

                  {/* Individual assets */}
                  {showAssets && (
                    <Scatter
                      name="Individual assets"
                      data={assetData}
                      fill="#6b756e"
                      shape="circle"
                      isAnimationActive={false}
                    />
                  )}

                  {/* Active portfolio */}
                  <Scatter
                    name="Active Portfolio"
                    data={activeData}
                    fill="#1e2421"
                    shape="diamond"
                    isAnimationActive={false}
                  />

                  {/* Global Min Variance */}
                  <Scatter
                    name="Min Variance (GMV)"
                    data={gmvData}
                    fill="#3b6d8c"
                    shape="circle"
                    isAnimationActive={false}
                  />

                  {/* Max Sharpe */}
                  {sharpeData.length > 0 && (
                    <Scatter
                      name="Max Sharpe"
                      data={sharpeData}
                      fill="#a9701a"
                      shape="star"
                      isAnimationActive={false}
                    />
                  )}
                </ScatterChart>
              </ResponsiveContainer>
            </div>

            <div className="mt-3 pt-3 border-t border-[#eceae3] text-[11px] text-[var(--muted)] leading-relaxed">
              <strong>Important:</strong> {frontier.returnConvention} {frontier.disclaimer}
            </div>
          </div>

          {/* Optimal Weights Comparison Table */}
          <div className="card overflow-hidden">
            <div className="px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-[14px] font-semibold text-[var(--navy)]">
                  Allocation Comparison ({frontier.assets.length} holdings)
                </h3>
                <p className="text-[12px] text-[var(--muted)] mt-0.5">
                  Loading a portfolio updates your sidebar <strong>draft</strong> only — click <strong>Apply Portfolio</strong> to recalculate VaR, ES, and stress tests.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => onLoadDraftWeights(weightsToExact100Pct(frontier.minVariance.weights, frontier.maxWeight), "Min Variance (GMV)")}
                  className="rounded-[5px] border border-[var(--border-strong)] bg-white hover:bg-[var(--surface-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--navy)] cursor-pointer"
                >
                  Load Min-Var Weights
                </button>
                {frontier.maxSharpe && (
                  <button
                    type="button"
                    onClick={() => onLoadDraftWeights(weightsToExact100Pct(frontier.maxSharpe!.weights, frontier.maxWeight), "Max Sharpe (Tangency)")}
                    className="rounded-[5px] bg-[var(--accent)] hover:bg-[var(--accent-hover)] px-3 py-1.5 text-xs font-semibold text-white cursor-pointer"
                  >
                    Load Max-Sharpe Weights
                  </button>
                )}
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Security</th>
                    <th className="text-right">Ann. mean</th>
                    <th className="text-right">Ann. vol</th>
                    <th className="text-right">Active %</th>
                    <th className="text-right">Min-Var %</th>
                    <th className="text-right">Max-Sharpe %</th>
                  </tr>
                </thead>
                <tbody>
                  {[...frontier.assets]
                    .sort((a, b) => b.activeWeight - a.activeWeight)
                    .map((asset) => {
                      const gmvW = frontier.minVariance.weights[asset.ticker] ?? 0;
                      const tanW = frontier.maxSharpe?.weights[asset.ticker] ?? null;
                      return (
                        <tr key={asset.ticker}>
                          <td>
                            <div className="font-medium text-[var(--navy)]">{asset.name}</div>
                            <div className="num text-[10.5px] text-[var(--muted)]">{asset.symbol}</div>
                          </td>
                          <td className="text-right num">{fmtPct(asset.expectedReturn, 1)}</td>
                          <td className="text-right num">{fmtPct(asset.volatility, 1)}</td>
                          <td className="text-right num">{fmtPct(asset.activeWeight, 1)}</td>
                          <td className="text-right num font-medium text-[#3b6d8c]">{fmtPct(gmvW, 1)}</td>
                          <td className="text-right num font-medium text-[var(--accent)]">
                            {tanW !== null ? fmtPct(tanW, 1) : "—"}
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
