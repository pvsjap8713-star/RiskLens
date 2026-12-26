"use client";

import { useEffect, useId, useRef, useState } from "react";
import { HelpCircle } from "lucide-react";

interface MetricHelpProps {
  title: string;
  body: string;
  tone?: "light" | "dark";
}

export function MetricHelp({ title, body, tone = "light" }: MetricHelpProps) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const ref = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    function onClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onClick);
    };
  }, [open]);

  return (
    <span ref={ref} className="relative inline-flex items-center align-middle">
      <button
        type="button"
        aria-label={`Explain ${title}`}
        aria-expanded={open}
        aria-controls={id}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((prev) => !prev);
        }}
        className={`inline-flex items-center justify-center rounded-full p-0.5 transition cursor-pointer ${
          tone === "dark"
            ? "text-slate-400 hover:text-white"
            : "text-[#8896a8] hover:text-[var(--navy)]"
        }`}
      >
        <HelpCircle className="h-3.5 w-3.5" />
      </button>
      {open && (
        <div
          id={id}
          role="tooltip"
          className="absolute left-1/2 -translate-x-1/2 bottom-full mb-2 z-50 w-64 rounded-[6px] border border-[var(--border-strong)] bg-white p-3 text-left shadow-md"
        >
          <div className="text-[11.5px] font-semibold text-[var(--navy)]">{title}</div>
          <p className="mt-1 text-[11.5px] font-normal normal-case tracking-normal leading-relaxed text-[var(--text-secondary)]">
            {body}
          </p>
        </div>
      )}
    </span>
  );
}
