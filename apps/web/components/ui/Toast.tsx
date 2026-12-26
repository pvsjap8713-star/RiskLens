"use client";

import { useEffect } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";

export interface ToastMessage {
  id: number;
  kind: "success" | "error" | "info";
  text: string;
}

interface ToastStackProps {
  toasts: ToastMessage[];
  onDismiss: (id: number) => void;
}

export function ToastStack({ toasts, onDismiss }: ToastStackProps) {
  useEffect(() => {
    if (toasts.length === 0) return;
    const timers = toasts.map((t) =>
      setTimeout(() => onDismiss(t.id), t.kind === "error" ? 6000 : 3500),
    );
    return () => timers.forEach(clearTimeout);
  }, [toasts, onDismiss]);

  if (toasts.length === 0) return null;

  return (
    <div
      aria-live="polite"
      className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-[360px] w-[calc(100vw-2rem)]"
    >
      {toasts.map((t) => {
        const style =
          t.kind === "success"
            ? "border-[#bfdfd6] bg-white text-[var(--text)]"
            : t.kind === "error"
            ? "border-[#e9c5c7] bg-white text-[var(--bad)]"
            : "border-[var(--border-strong)] bg-white text-[var(--text)]";
        const Icon =
          t.kind === "success" ? CheckCircle2 : t.kind === "error" ? AlertCircle : Info;
        const iconColor =
          t.kind === "success"
            ? "text-[var(--good)]"
            : t.kind === "error"
            ? "text-[var(--bad)]"
            : "text-[var(--accent)]";
        return (
          <div
            key={t.id}
            role="status"
            className={`panel-enter flex items-start gap-2.5 rounded-[6px] border px-3.5 py-2.5 shadow-sm text-xs ${style}`}
          >
            <Icon className={`h-4 w-4 shrink-0 mt-0.5 ${iconColor}`} />
            <span className="flex-1 leading-relaxed">{t.text}</span>
            <button
              type="button"
              onClick={() => onDismiss(t.id)}
              aria-label="Dismiss notification"
              className="text-[var(--muted)] hover:text-[var(--text)] cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
