"use client";

import { useEffect, useState } from "react";
import { Archive, Download, FileText, Search, Table2 } from "lucide-react";
import type { CleaningLogEntry, DataStatus, PortfolioMode, PortfolioPayload } from "@/lib/types";
import { fmtDate } from "@/lib/format";
import type { ToastMessage } from "./ui/Toast";

interface MethodTabProps {
  data: PortfolioPayload;
  status: DataStatus | null;
  appliedMode: PortfolioMode;
  appliedWeightsPct: Record<string, number>;
  appliedAmountsInr: Record<string, number>;
  appliedPortfolioValue: number;
  riskFreeRate: number;
  onNotify?: (kind: ToastMessage["kind"], text: string) => void;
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
  onNotify,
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
      onNotify?.("success", `Downloaded ${a.download}.`);
    } catch (err) {
      setDlError(err instanceof Error ? err.message : "Download failed.");
    } finally {
      setDownloading(null);
    }
  }

  return (
    <div className="space-y-5">
      {/* Reports Desk */}
      <div className="card p-5">
        <div className="panel-header">
          <div>
            <h2 className="text-[14px] font-semibold text-[var(--navy)]">Export Risk Reports (Active Portfolio)</h2>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Generated server-side from the exact same Python quantitative engine powering this dashboard
            </p>
          </div>
          <span className="tag bg-[var(--surface-tint)] text-[var(--text-secondary)] border border-[var(--border)] num">
            {data.holdings.length} holding{data.holdings.length === 1 ? "" : "s"}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mt-4">
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => void downloadExport("pdf")}
            className="text-left rounded-[6px] border border-[#cfe0f4] bg-[var(--accent-soft)] hover:bg-[#e1ecf8] disabled:opacity-50 p-3.5 transition cursor-pointer"
          >
            <div className="flex items-center justify-between text-[var(--accent)]">
              <FileText className="w-4 h-4" />
              <Download className="w-3.5 h-3.5" />
            </div>
            <div className="text-[12.5px] font-semibold text-[var(--navy)] mt-2">
              {downloading === "pdf" ? "Generating PDF…" : "Branded PDF Report"}
            </div>
            <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">Executive print-ready summary</div>
          </button>

          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => void downloadExport("html")}
            className="text-left rounded-[6px] border border-[var(--border-strong)] bg-white hover:bg-[var(--surface-subtle)] disabled:opacity-50 p-3.5 transition cursor-pointer"
          >
            <div className="flex items-center justify-between text-[var(--navy)]">
              <FileText className="w-4 h-4" />
              <Download className="w-3.5 h-3.5 text-[var(--muted)]" />
            </div>
            <div className="text-[12.5px] font-semibold text-[var(--navy)] mt-2">
              {downloading === "html" ? "Building HTML…" : "Interactive HTML"}
            </div>
            <div className="text-[11px] text-[var(--muted)] mt-0.5">Offline self-contained charts</div>
          </button>

          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => void downloadExport("csv")}
            className="text-left rounded-[6px] border border-[var(--border-strong)] bg-white hover:bg-[var(--surface-subtle)] disabled:opacity-50 p-3.5 transition cursor-pointer"
          >
            <div className="flex items-center justify-between text-[var(--navy)]">
              <Table2 className="w-4 h-4" />
              <Download className="w-3.5 h-3.5 text-[var(--muted)]" />
            </div>
            <div className="text-[12.5px] font-semibold text-[var(--navy)] mt-2">
              {downloading === "csv" ? "Building CSV…" : "Summary CSV"}
            </div>
            <div className="text-[11px] text-[var(--muted)] mt-0.5">Key portfolio &amp; risk metrics</div>
          </button>

          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => void downloadExport("zip")}
            className="text-left rounded-[6px] border border-[var(--border-strong)] bg-white hover:bg-[var(--surface-subtle)] disabled:opacity-50 p-3.5 transition cursor-pointer"
          >
            <div className="flex items-center justify-between text-[var(--navy)]">
              <Archive className="w-4 h-4" />
              <Download className="w-3.5 h-3.5 text-[var(--muted)]" />
            </div>
            <div className="text-[12.5px] font-semibold text-[var(--navy)] mt-2">
              {downloading === "zip" ? "Bundling ZIP…" : "Full Analytics Bundle"}
            </div>
            <div className="text-[11px] text-[var(--muted)] mt-0.5">14-CSV quantitative export</div>
          </button>
        </div>
        {dlError && <p className="mt-2.5 text-xs text-[var(--bad)]">{dlError}</p>}
      </div>

      {/* Data snapshot & asset verification */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border)]">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">Active Data Snapshot &amp; Verification</h3>
        </div>
        {status && (
          <div className="grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-[var(--border)] border-b border-[var(--border)] bg-[var(--surface-subtle)] text-xs">
            <div className="p-3.5">
              <div className="text-[10.5px] text-[var(--muted)]">Snapshot version</div>
              <div className="num font-semibold text-[var(--navy)] mt-0.5 truncate">{status.versionId}</div>
            </div>
            <div className="p-3.5">
              <div className="text-[10.5px] text-[var(--muted)]">Historical coverage</div>
              <div className="font-semibold text-[var(--navy)] mt-0.5">
                {fmtDate(status.startDate)} – {fmtDate(status.dataThrough)}
              </div>
            </div>
            <div className="p-3.5">
              <div className="text-[10.5px] text-[var(--muted)]">Clean trading days</div>
              <div className="num font-semibold text-[var(--navy)] mt-0.5">
                {status.rowCount.toLocaleString("en-IN")}
              </div>
            </div>
            <div className="p-3.5">
              <div className="text-[10.5px] text-[var(--muted)]">Logged actions</div>
              <div className="num font-semibold text-[var(--navy)] mt-0.5">
                {status.changeCount} <span className="font-normal font-sans text-[var(--muted)]">(incl. holidays)</span>
              </div>
            </div>
          </div>
        )}
        {data.meta.dataQualitySummary.length > 0 && (
          <div className="overflow-x-auto">
            <table className="data-table">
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
                    <td className="num font-medium text-[var(--navy)]">{String(row.Asset)}</td>
                    <td className="text-[var(--text-secondary)]">{String(row["Data check"])}</td>
                    <td className="whitespace-nowrap">{String(row["History from"])}</td>
                    <td className="text-right num">{String(row["Prices repaired from NSE"])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Assumptions & Limitations */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="card p-5">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">Model Assumptions &amp; Conventions</h3>
          <ul className="mt-3 space-y-2 text-[12.5px] text-[var(--text-secondary)] list-disc pl-4 leading-relaxed">
            {data.disclosures.assumptions.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
        <div className="card p-5">
          <h3 className="text-[14px] font-semibold text-[var(--navy)]">Known Limitations &amp; Licensing</h3>
          <ul className="mt-3 space-y-2 text-[12.5px] text-[var(--text-secondary)] list-disc pl-4 leading-relaxed">
            <li>
              <strong>Data licensing:</strong> Historical prices originate from Yahoo Finance (personal/educational use only, cross-checked against NSE bhavcopy archives). Swap in an authorised API via{" "}
              <code className="num bg-[var(--surface-tint)] px-1 rounded text-[11.5px]">RISKLENS_DATA_PROVIDER</code> before public redistribution.
            </li>
            {data.disclosures.limitations.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      </div>

      {/* Verified Extreme Market Moves Audit Record */}
      {extremeMoves.length > 0 && (
        <div className="card overflow-hidden">
          <div className="px-5 py-4 border-b border-[var(--border)]">
            <h3 className="text-[14px] font-semibold text-[var(--navy)]">
              Verified Extreme Market Moves ({extremeMoves.length} audited)
            </h3>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Single-day moves exceeding 20% independently verified against official NSE Bhavcopy files and corporate actions — retained unchanged in all risk calculations.
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="data-table">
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
                    <td className="num font-medium text-[var(--navy)] whitespace-nowrap">{m.ticker.replace(".NS", "")}</td>
                    <td className="whitespace-nowrap">{fmtDate(m.date)}</td>
                    <td className={`text-right num font-semibold whitespace-nowrap ${m.recorded_return < 0 ? "text-[var(--bad)]" : "text-[var(--good)]"}`}>
                      {(m.recorded_return * 100 >= 0 ? "+" : "") + (m.recorded_return * 100).toFixed(2)}%
                    </td>
                    <td>
                      <span className="tag bg-[var(--accent-soft)] border border-[#cfe0f4] text-[var(--accent)]">
                        {m.verification_result.replaceAll("_", " ")}
                      </span>
                    </td>
                    <td className="text-xs text-[var(--muted)] min-w-[200px]">{m.corporate_action_assessment}</td>
                    <td className="whitespace-nowrap">{fmtDate(m.reviewed_at)}</td>
                    <td className="whitespace-nowrap">
                      {m.source.startsWith("https://") ? (
                        <a href={m.source} target="_blank" rel="noreferrer" className="text-xs text-[var(--accent)] hover:underline">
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
        </div>
      )}

      {/* Stage 1b cleaning audit log */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 border-b border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-[14px] font-semibold text-[var(--navy)]">
              Data Cleaning Audit Trail ({filtered.length} entries)
            </h3>
            <p className="text-[12px] text-[var(--muted)] mt-0.5">
              Verified Stage 1b / NSE bhavcopy repair records stored in Neon Postgres
            </p>
          </div>
          <div className="relative w-full sm:w-60">
            <Search className="w-3.5 h-3.5 text-[var(--muted)] absolute left-2.5 top-2 pointer-events-none" />
            <input
              type="text"
              value={logFilter}
              onChange={(e) => setLogFilter(e.target.value)}
              placeholder="Filter ticker, issue, reason…"
              className="w-full rounded-[5px] border border-[var(--border)] pl-8 pr-3 py-1.5 text-xs focus:border-[var(--accent)] focus:outline-none"
            />
          </div>
        </div>
        <div className="max-h-[380px] overflow-auto">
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
                  <td className="num font-medium text-[var(--navy)]">{entry.ticker ?? "—"}</td>
                  <td>{entry.issue ?? "—"}</td>
                  <td className="text-right num">{entry.raw_price !== null ? entry.raw_price.toFixed(2) : "—"}</td>
                  <td className="text-right num">{entry.clean_price !== null ? entry.clean_price.toFixed(2) : "—"}</td>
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
