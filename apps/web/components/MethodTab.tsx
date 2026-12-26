"use client";

import { useEffect, useState } from "react";
import { Download, FileText, Archive, Table2 } from "lucide-react";
import type { CleaningLogEntry, DataStatus, PortfolioMode, PortfolioPayload } from "@/lib/types";
import { fmtDate } from "@/lib/format";

interface MethodTabProps {
  data: PortfolioPayload;
  status: DataStatus | null;
  appliedMode: PortfolioMode;
  appliedWeightsPct: Record<string, number>;
  appliedAmountsInr: Record<string, number>;
  appliedPortfolioValue: number;
  riskFreeRate: number;
}

interface ExtremeMoveEntry {
  ticker: string;
  date: string;
  recorded_return: number;
  nse_close: number | null;
  nse_prev_close: number | null;
  source: string;
  verification_result: string;
  corporate_action_assessment: string;
  notes: string;
  reviewed_at: string;
}

export function MethodTab({
  data,
  status,
  appliedMode,
  appliedWeightsPct,
  appliedAmountsInr,
  appliedPortfolioValue,
  riskFreeRate,
}: MethodTabProps) {
  const [log, setLog] = useState<CleaningLogEntry[]>([]);
  const [extremeMoves, setExtremeMoves] = useState<ExtremeMoveEntry[]>([]);
  const [logFilter, setLogFilter] = useState("");
  const [downloading, setDownloading] = useState<string | null>(null);
  const [dlError, setDlError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/v1/data/cleaning-log")
      .then((r) => (r.ok ? r.json() : { entries: [] }))
      .then((j) => setLog(j.entries ?? []))
      .catch(() => setLog([]));
    fetch("/api/v1/data/verified-extreme-moves")
      .then((r) => (r.ok ? r.json() : { entries: [] }))
      .then((j) => setExtremeMoves(j.entries ?? []))
      .catch(() => setExtremeMoves([]));
  }, [data.meta.versionId]);

  const filtered = log.filter((entry) => {
    if (!logFilter.trim()) return true;
    const q = logFilter.toLowerCase();
    return (
      (entry.ticker ?? "").toLowerCase().includes(q) ||
      (entry.issue ?? "").toLowerCase().includes(q) ||
      (entry.treatment ?? "").toLowerCase().includes(q) ||
      (entry.reason ?? "").toLowerCase().includes(q)
    );
  });

  async function downloadExport(format: "csv" | "html" | "zip" | "pdf") {
    setDownloading(format);
    setDlError(null);
    try {
      const withBt = format === "zip" || format === "pdf";
      const res = await fetch(`/api/v1/portfolio/export?format=${format}&includeBacktest=${withBt}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          appliedMode === "amount"
            ? { mode: "amount", amounts: appliedAmountsInr, riskFreeRate, costBps: data.meta.costBps }
            : {
                mode: "percent",
                weights: appliedWeightsPct,
                portfolioValueInr: appliedPortfolioValue,
                riskFreeRate,
                costBps: data.meta.costBps,
              },
        ),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Export failed (${res.status})` }));
        throw new Error(err.detail || "Export failed");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download =
        format === "csv"
          ? "risklens_summary.csv"
          : format === "html"
          ? "risklens_report.html"
          : format === "pdf"
          ? "risklens_report.pdf"
          : "risklens_bundle.zip";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setDlError(err instanceof Error ? err.message : "Download failed.");
    } finally {
      setDownloading(null);
    }
  }

  return (
    <div className="space-y-5">
      {/* Downloads */}
      <div className="card p-5">
        <h3 className="text-sm font-semibold text-[#10203c]">Download Reports (Active Portfolio)</h3>
        <p className="text-xs text-[var(--muted)] mt-0.5">
          Generated server-side from the exact same Python formulas powering this dashboard
        </p>
        <div className="flex flex-wrap gap-3 mt-4">
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => downloadExport("pdf")}
            className="inline-flex items-center gap-2 rounded-md bg-[#1b64be] hover:bg-[#2374d6] disabled:opacity-50 text-white px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            <FileText className="w-4 h-4" />
            {downloading === "pdf" ? "Generating PDF..." : "Branded PDF report"}
          </button>
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => downloadExport("html")}
            className="inline-flex items-center gap-2 rounded-md bg-[#10203c] hover:bg-[#1b3158] disabled:opacity-50 text-white px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            <FileText className="w-4 h-4" />
            {downloading === "html" ? "Building HTML..." : "Interactive HTML report"}
          </button>
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => downloadExport("csv")}
            className="inline-flex items-center gap-2 rounded-md border border-[var(--border)] bg-white hover:bg-slate-50 disabled:opacity-50 text-[#10203c] px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            <Table2 className="w-4 h-4" />
            {downloading === "csv" ? "Building CSV..." : "Summary CSV"}
          </button>
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => downloadExport("zip")}
            className="inline-flex items-center gap-2 rounded-md border border-[var(--border)] bg-white hover:bg-slate-50 disabled:opacity-50 text-[#10203c] px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            <Archive className="w-4 h-4" />
            {downloading === "zip" ? "Bundling ZIP..." : "Full analytics bundle (ZIP)"}
            <Download className="w-3.5 h-3.5 text-slate-400" />
          </button>
        </div>
        {dlError && <p className="mt-2.5 text-xs text-red-700">{dlError}</p>}
      </div>

      {/* Data snapshot & asset verification */}
      <div className="card p-5 overflow-x-auto">
        <h3 className="text-sm font-semibold text-[#10203c]">Active Data Snapshot &amp; Verification</h3>
        {status && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-3 text-xs">
            <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
              <div className="text-[10.5px] uppercase text-[var(--muted)]">Version ID</div>
              <div className="font-mono font-semibold text-slate-900 mt-0.5 truncate">{status.versionId}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
              <div className="text-[10.5px] uppercase text-[var(--muted)]">Coverage</div>
              <div className="font-semibold text-slate-900 mt-0.5">
                {fmtDate(status.startDate)} – {fmtDate(status.dataThrough)}
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
              <div className="text-[10.5px] uppercase text-[var(--muted)]">Clean dates</div>
              <div className="font-semibold text-slate-900 mt-0.5 tabular">{status.rowCount.toLocaleString("en-IN")}</div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 border border-slate-100">
              <div className="text-[10.5px] uppercase text-[var(--muted)]">Logged actions</div>
              <div className="font-semibold text-slate-900 mt-0.5 tabular">
                {status.changeCount} <span className="font-normal text-[var(--muted)]">(incl. holidays)</span>
              </div>
            </div>
          </div>
        )}
        {data.meta.dataQualitySummary.length > 0 && (
          <table className="data-table mt-4">
            <thead>
              <tr>
                <th>Asset</th>
                <th>Data check</th>
                <th>History from</th>
                <th className="text-right">Repaired from NSE</th>
              </tr>
            </thead>
            <tbody>
              {data.meta.dataQualitySummary.map((row) => (
                <tr key={String(row.Asset)}>
                  <td className="font-medium text-slate-900">{String(row.Asset)}</td>
                  <td>{String(row["Data check"])}</td>
                  <td>{String(row["History from"])}</td>
                  <td className="text-right">{String(row["Prices repaired from NSE"])}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Assumptions & Limitations */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-[#10203c]">Model Assumptions &amp; Conventions</h3>
          <ul className="mt-3 space-y-2 text-xs text-slate-700 list-disc pl-4 leading-relaxed">
            {data.disclosures.assumptions.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-[#10203c]">Known Limitations &amp; Licensing Disclosure</h3>
          <ul className="mt-3 space-y-2 text-xs text-slate-700 list-disc pl-4 leading-relaxed">
            <li>
              <strong>Data licensing:</strong> Historical prices originate from Yahoo Finance (personal/educational use
              only, cross-checked against NSE bhavcopy files). Swap in a licensed API provider via{" "}
              <code className="bg-slate-100 px-1 rounded">RISKLENS_DATA_PROVIDER</code> before commercial redistribution.
            </li>
            {data.disclosures.limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      </div>

      {/* Verified Extreme Market Moves Audit Record */}
      {extremeMoves.length > 0 && (
        <div className="card p-5 overflow-x-auto">
          <h3 className="text-sm font-semibold text-[#10203c]">
            Verified Extreme Market Moves ({extremeMoves.length} reviewed)
          </h3>
          <p className="text-xs text-[var(--muted)] mt-0.5">
            Moves exceeding 20% in a single day that were independently verified against official NSE Bhavcopy files and
            corporate-action checks — retained unchanged for VaR, Expected Shortfall, backtesting and stress tests.
          </p>
          <table className="data-table mt-3">
            <thead>
              <tr>
                <th>Ticker</th>
                <th>Date</th>
                <th className="text-right">Return</th>
                <th>Status</th>
                <th>Corporate-action check</th>
                <th>Reviewed</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {extremeMoves.map((m) => (
                <tr key={`${m.ticker}-${m.date}`}>
                  <td className="font-medium text-slate-900 whitespace-nowrap">{m.ticker.replace(".NS", "")}</td>
                  <td className="whitespace-nowrap">{fmtDate(m.date)}</td>
                  <td className={`text-right font-semibold whitespace-nowrap ${m.recorded_return < 0 ? "text-red-700" : "text-emerald-700"}`}>
                    {(m.recorded_return * 100 >= 0 ? "+" : "") + (m.recorded_return * 100).toFixed(2)}%
                  </td>
                  <td>
                    <span className="inline-block rounded-full bg-blue-50 border border-blue-200 px-2 py-0.5 text-[10px] font-semibold text-[#1b64be] whitespace-nowrap">
                      {m.verification_result.replaceAll("_", " ")}
                    </span>
                  </td>
                  <td className="text-xs text-[var(--muted)] min-w-[200px]">{m.corporate_action_assessment}</td>
                  <td className="whitespace-nowrap">{fmtDate(m.reviewed_at)}</td>
                  <td className="whitespace-nowrap">
                    {m.source.startsWith("https://") ? (
                      <a href={m.source} target="_blank" rel="noreferrer" className="text-xs text-[#1b64be] hover:underline">
                        NSE Bhavcopy
                      </a>
                    ) : (
                      m.source
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Stage 1b cleaning audit log */}
      <div className="card p-5 overflow-x-auto">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h3 className="text-sm font-semibold text-[#10203c]">Data Cleaning Audit Trail ({filtered.length} entries)</h3>
            <p className="text-xs text-[var(--muted)]">Stored in Neon Postgres from verified Stage 1b / NSE bhavcopy checks</p>
          </div>
          <input
            type="text"
            value={logFilter}
            onChange={(e) => setLogFilter(e.target.value)}
            placeholder="Filter ticker, issue, reason..."
            className="rounded-md border border-[var(--border)] px-3 py-1.5 text-xs w-60"
          />
        </div>
        <div className="max-h-[360px] overflow-y-auto border border-slate-100 rounded-md">
          <table className="data-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Ticker</th>
                <th>Issue</th>
                <th className="text-right">Raw</th>
                <th className="text-right">Clean</th>
                <th>Treatment</th>
                <th>Reason</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((entry, idx) => (
                <tr key={`${entry.date}-${entry.ticker}-${idx}`}>
                  <td className="whitespace-nowrap">{fmtDate(entry.date)}</td>
                  <td className="font-medium text-slate-900">{entry.ticker ?? "—"}</td>
                  <td>{entry.issue ?? "—"}</td>
                  <td className="text-right">{entry.raw_price !== null ? entry.raw_price.toFixed(2) : "—"}</td>
                  <td className="text-right">{entry.clean_price !== null ? entry.clean_price.toFixed(2) : "—"}</td>
                  <td className="whitespace-nowrap">{entry.treatment ?? "—"}</td>
                  <td className="text-xs text-[var(--muted)] min-w-[200px]">{entry.reason ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
