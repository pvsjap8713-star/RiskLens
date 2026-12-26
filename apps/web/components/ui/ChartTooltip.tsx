"use client";

import { fmtDate } from "@/lib/format";

interface PayloadItem {
  name?: string;
  dataKey?: string | number;
  value?: number | string;
  color?: string;
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: PayloadItem[];
  label?: string | number;
  labelIsDate?: boolean;
  labelFormatter?: (label: string) => string;
  valueFormatter?: (value: number, name: string) => string;
}

export function ChartTooltip({
  active,
  payload,
  label,
  labelIsDate = true,
  labelFormatter,
  valueFormatter,
}: ChartTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;

  const heading = labelFormatter
    ? labelFormatter(String(label ?? ""))
    : labelIsDate && label
    ? fmtDate(String(label))
    : String(label ?? "");

  return (
    <div className="rounded-[6px] border border-[var(--border-strong)] bg-white px-3 py-2 shadow-sm text-xs">
      {heading && (
        <div className="mb-1.5 border-b border-[#eceae3] pb-1 font-medium text-[var(--text)]">
          {heading}
        </div>
      )}
      <div className="space-y-1">
        {payload.map((item, idx) => {
          const name = String(item.name ?? item.dataKey ?? "");
          const raw = Number(item.value);
          const display = Number.isFinite(raw)
            ? valueFormatter
              ? valueFormatter(raw, name)
              : raw.toFixed(2)
            : String(item.value ?? "—");
          return (
            <div key={`${name}-${idx}`} className="flex items-center justify-between gap-4">
              <span className="inline-flex items-center gap-1.5 text-[var(--text-secondary)]">
                <span
                  className="h-2 w-2 rounded-[2px] shrink-0"
                  style={{ backgroundColor: item.color ?? "#1b231f" }}
                />
                <span className="truncate max-w-[160px]">{name}</span>
              </span>
              <span className="num font-medium text-[var(--text)] whitespace-nowrap">{display}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
