export const MODEL_COLORS: Record<string, string> = {
  Historical: "#1B64BE",
  Normal: "#B45309",
  EWMA: "#B91C1C",
  FHS: "#6A4CE2",
};

export const ASSET_COLORS = [
  "#10203C",
  "#1B64BE",
  "#0F766E",
  "#B45309",
  "#6A4CE2",
  "#BE123C",
  "#475569",
];

export function fmtPct(value: number | null | undefined, digits = 2, signed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const pct = value * 100;
  const sign = signed && pct > 0 ? "+" : "";
  return `${sign}${pct.toFixed(digits)}%`;
}

export function fmtInr(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || !Number.isFinite(amount)) return "—";
  const rounded = Math.round(Math.abs(amount));
  const formatted = new Intl.NumberFormat("en-IN").format(rounded);
  return amount < 0 ? `-INR ${formatted}` : `INR ${formatted}`;
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" });
}

export function fmtP(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value < 0.001 ? "< 0.001" : value.toFixed(3);
}

export function fmtRatio(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toFixed(digits);
}

export function verdict(p: number | null | undefined, alpha = 0.05): { label: string; cls: string } {
  if (p === null || p === undefined || !Number.isFinite(p)) {
    return { label: "Not calculable", cls: "bg-slate-100 text-slate-600" };
  }
  if (p < alpha) {
    return { label: "REJECTED", cls: "bg-red-50 text-red-700 border border-red-200" };
  }
  return { label: "Not rejected", cls: "bg-emerald-50 text-emerald-700 border border-emerald-200" };
}

export function shortDateAxis(iso: string): string {
  const [y, m] = iso.split("-");
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${months[Number(m) - 1] ?? m} '${y.slice(2)}`;
}
