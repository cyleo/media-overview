"use client";

import { useEffect, useId, useRef, useSyncExternalStore, type ReactNode } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useT } from "@/lib/i18n";
import { ChevronDown, SlidersHorizontal, X } from "lucide-react";

/** One look for every text input and select. */
export const inputClass =
  "w-full bg-background/60 border border-foreground/10 rounded-lg px-3 py-2 text-sm font-medium outline-none focus:ring-2 ring-primary/50 transition-all";

/** Label that wraps its control, so screen readers and taps on the label reach the input. */
export function Field({ label, children, className = "" }: { label: ReactNode; children: ReactNode; className?: string }) {
  return (
    <label className={`flex flex-col gap-1 ${className}`}>
      <span className="text-[10px] font-bold uppercase tracking-wider opacity-60 flex items-center gap-1">{label}</span>
      {children}
    </label>
  );
}

/** Centered dialog: backdrop tap and Escape close it, focus moves in and returns on close. */
export function Modal({
  isOpen,
  onClose,
  label,
  children,
  className = "",
}: {
  isOpen: boolean;
  onClose: () => void;
  label: string;
  children: ReactNode;
  className?: string;
}) {
  const panel = useRef<HTMLDivElement>(null);
  const c = useT("common");

  useEffect(() => {
    if (!isOpen) return;
    const opener = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") return onClose();
      if (e.key !== "Tab" || !panel.current) return;
      const items = panel.current.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      );
      const first = items[0];
      const last = items[items.length - 1];
      if (!first) return e.preventDefault();
      const here = document.activeElement;
      if (e.shiftKey ? here === first || here === panel.current : here === last) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      opener?.focus?.();
    };
  }, [isOpen, onClose]);

  return (
    <AnimatePresence>
      {isOpen && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center p-4 md:p-6">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="absolute inset-0 bg-black/50 backdrop-blur-md"
          />
          <motion.div
            ref={panel}
            role="dialog"
            aria-modal="true"
            aria-label={label}
            tabIndex={-1}
            initial={{ opacity: 0, scale: 0.95, y: 20 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 20 }}
            className={`relative w-full max-h-[90dvh] overflow-y-auto glass-panel rounded-3xl shadow-2xl border border-white/20 outline-none ${className}`}
          >
            <button
              onClick={onClose}
              aria-label={c.close}
              className="absolute top-3 right-3 z-20 p-2.5 bg-black/40 hover:bg-black/60 text-white rounded-full transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
            {children}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

const FILTERS_OPEN_KEY = "media-overview:filters-open";
const filtersOpenListeners = new Set<() => void>();
const subscribeFiltersOpen = (cb: () => void) => {
  filtersOpenListeners.add(cb);
  return () => void filtersOpenListeners.delete(cb);
};
const readFiltersOpen = () => {
  try {
    return localStorage.getItem(FILTERS_OPEN_KEY) === "1";
  } catch {
    return false;
  }
};

/**
 * Fold-out filters: a compact toggle (count badge, rotating chevron) and a panel that slides open.
 * `lead` (e.g. a search box) shares the row with the toggle. Closed by default; the choice is remembered.
 * While closed, `summary` shows what is applied.
 */
export function FilterPanel({
  activeCount,
  summary,
  lead,
  children,
  className = "",
}: {
  activeCount: number;
  summary?: string;
  lead?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const panelId = useId();
  const t = useT("shell");
  const open = useSyncExternalStore(subscribeFiltersOpen, readFiltersOpen, () => false);
  const toggle = () => {
    try {
      localStorage.setItem(FILTERS_OPEN_KEY, open ? "0" : "1");
    } catch {}
    filtersOpenListeners.forEach((l) => l());
  };
  const note = !open && activeCount > 0 && summary ? (
    <span className="text-sm text-foreground/50 truncate min-w-0">{summary}</span>
  ) : null;

  return (
    <div className={`flex flex-col gap-3 ${className}`}>
      <div className="flex items-center gap-3">
        {lead && <div className="flex-1 min-w-0">{lead}</div>}
        <button
          type="button"
          onClick={toggle}
          aria-expanded={open}
          aria-controls={panelId}
          className="shrink-0 flex items-center gap-2 px-3 sm:px-4 py-3 rounded-2xl border border-foreground/10 bg-foreground/5 hover:bg-foreground/10 text-sm font-medium transition-colors focus-visible:ring-2 ring-primary outline-none"
        >
          <SlidersHorizontal className="w-4 h-4" aria-hidden="true" />
          <span className={lead ? "hidden sm:inline" : ""}>{t.filters}</span>
          {activeCount > 0 && (
            <span className="min-w-5 h-5 px-1.5 rounded-full bg-primary text-primary-foreground text-xs font-bold flex items-center justify-center">
              {activeCount}
            </span>
          )}
          <ChevronDown className={`w-4 h-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden="true" />
        </button>
        {!lead && note}
      </div>
      {lead && note}
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            id={panelId}
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
            className="overflow-hidden"
          >
            {children}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
