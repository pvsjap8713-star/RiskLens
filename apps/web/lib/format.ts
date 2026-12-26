export const MODEL_COLORS: Record<string, string> = {
  Historical: "#2468B8",
  Normal: "#B7791F",
  EWMA: "#B83B42",
  FHS: "#5B4DB8",
};

export const MODEL_DASH: Record<string, string | undefined> = {
  Historical: undefined,
  Normal: "6 3",
  EWMA: "2 2",
  FHS: undefined,
};

export const ASSET_COLORS = [
  "#14233D",
  "#2468B8",
  "#16836B",
  "#B7791F",
  "#5B4DB8",
  "#B83B42",
  "#4A596D",
  "#357B8C",
  "#8A5A44",
  "#6C7A89",
];

export const CHART_GRID = "#E6EBF1";
export const CHART_AXIS = "#667386";

export function fmtPct(value: number | null | undefined, digits = 2, signed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const pct = value * 100;
  const sign = signed && pct > 0 ? "+" : "";
  return `${sign}${pct.toFixed(digits)}%`;
}

export function fmtInr(amount: number | null | undefined, signed = false): string {
  if (amount === null || amount === undefined || !Number.isFinite(amount)) return "—";
  const rounded = Math.round(Math.abs(amount));
  const formatted = new Intl.NumberFormat("en-IN").format(rounded);
  if (amount < 0) return `−₹${formatted}`;
  if (signed && amount > 0) return `+₹${formatted}`;
  return `₹${formatted}`;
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

export function verdict(
  p: number | null | undefined,
  alpha = 0.05,
): { label: string; symbol: string; cls: string } {
  if (p === null || p === undefined || !Number.isFinite(p)) {
    return {
      label: "N/A",
      symbol: "—",
      cls: "bg-[var(--surface-tint)] text-[var(--muted)] border border-[var(--border)]",
    };
  }
  if (p < alpha) {
    return {
      label: "Rejected",
      symbol: "!",
      cls: "bg-[var(--bad-soft)] text-[var(--bad)] border border-[#e9c5c7]",
    };
  }
  return {
    label: "Not rejected",
    symbol: "✓",
    cls: "bg-[var(--good-soft)] text-[var(--good)] border border-[#bfdfd6]",
  };
}

export function shortDateAxis(iso: string): string {
  const [y, m] = iso.split("-");
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${months[Number(m) - 1] ?? m} '${y.slice(2)}`;
}

export function directionMark(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val) || Math.abs(val) < 1e-9) return "";
  return val > 0 ? "▲" : "▼";
}
