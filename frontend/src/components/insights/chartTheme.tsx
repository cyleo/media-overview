import { ReactNode } from "react";
import { useT } from "@/lib/i18n";
import { OTHER_COLOR, categoryColor, platformColor } from "@/lib/colors";

/*
 * Chart colors come from lib/colors.ts, the same source as the cover borders: the colour follows the
 * entity (platform or category), not its rank. Mid-tone hues read on both the light and the dark panel,
 * but some are under 3:1 on the light panel: every chart therefore lists its values in text too.
 * The CSS vars below only carry the axis text and grid lines.
 */
export const CHART_CSS = `
.insights { --chart-muted: #898781; --chart-grid: #e1e0d9; --series-other: #52525b; } /* = OTHER_COLOR; StoresAndCopy reads it */
@media (prefers-color-scheme: dark) {
  .insights { --chart-muted: #898781; --chart-grid: #2c2c2a; --series-other: #52525b; }
}`;

// Buckets, not entities: gray, never a platform or category colour ("Unknown" = no store or platform recorded).
export const isOtherKey = (k: string) => k === "Other" || k === "Other stores" || k === "Unknown";

/** Mix a hex colour towards white by `amount` (0..1). */
function lighten(hex: string, amount: number) {
  const n = parseInt(hex.slice(1), 16);
  const ch = (shift: number) => Math.round(((n >> shift) & 255) + (255 - ((n >> shift) & 255)) * amount);
  return `#${[16, 8, 0].map((s) => ch(s).toString(16).padStart(2, "0")).join("")}`;
}

// Stores have no brand colour in lib/colors.ts: they take these distinct hues by rank (7 = the split limit).
const STORE_COLORS = ["#3b82f6", "#f97316", "#14b8a6", "#e11d48", "#a855f7", "#eab308", "#64748b"];

/**
 * Colour per key plus the stack order. Splits by category use `categoryColor`; splits by platform use
 * `platformColor(key, mediaType)`, so a chart matches the cover borders. Keys are coloured in `ranked`
 * order; when a later key resolves to a colour already taken (e.g. "Switch" and "Nintendo Switch", or
 * "Physical" falling back to the category colour next to "Blu-ray"), it is lightened by 30% per repeat.
 */
export function seriesColors(splitBy: "media_type" | "platform" | "store", ranked: string[], mediaType?: string) {
  const order = [...new Set(ranked)].filter((k) => !isOtherKey(k));
  const resolved = new Map<string, string>();
  const taken = new Map<string, number>();
  const entity = (k: string) =>
    splitBy === "store" ? STORE_COLORS[order.indexOf(k) % STORE_COLORS.length] : (splitBy === "media_type" ? categoryColor(k) : platformColor(k, mediaType)) ?? OTHER_COLOR;
  for (const k of order) {
    const base = entity(k);
    const n = taken.get(base) ?? 0;
    taken.set(base, n + 1);
    resolved.set(k, n === 0 ? base : lighten(base, Math.min(0.3 * n, 0.7)));
  }
  const color = (k: string) => resolved.get(k) ?? (isOtherKey(k) ? OTHER_COLOR : entity(k));
  // Stack in rank order, "Other" on top.
  const rank = (k: string) => (isOtherKey(k) ? 99 : order.indexOf(k) < 0 ? 98 : order.indexOf(k));
  const stack = (keys: string[]) => [...keys].sort((a, b) => rank(a) - rank(b));
  return { color, stack };
}

export type Money = (v: number | null | undefined) => string;

/** Display name of an API key: buckets and media types translated; the raw key stays the identity for colours and drill logic. */
export function useKeyLabel() {
  const t = useT("insights");
  const c = useT("common");
  return (k: string) => (k === "Other stores" ? t.otherStores : k === "Unknown" ? t.unknown : c.mediaTypes[k] ?? k);
}

export function moneyFormatter(currency: string, locale?: string): Money {
  return (v: number | null | undefined) =>
    v == null ? "–" : `${currency}${v.toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export const pct = (part: number, whole: number) => (whole > 0 ? `${Math.round((part / whole) * 100)}%` : "–");

/** Glass card with a title row; `action` sits right of the title (a toggle). */
export function ChartCard({ title, action, children, className = "" }: { title: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`glass-panel p-5 md:p-6 rounded-3xl flex flex-col gap-4 min-w-0 ${className}`}>
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h2 className="text-lg font-bold tracking-tight">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

/** Tooltip body: value first (strong), the series name after it, keyed by a short line in its colour. */
export function TooltipBox({ title, rows }: { title?: string; rows: { color?: string; label: string; value: string }[] }) {
  return (
    <div className="rounded-2xl border border-foreground/10 bg-background/95 backdrop-blur-xl shadow-xl px-3 py-2 text-xs">
      {title && <div className="font-semibold mb-1">{title}</div>}
      {rows.map((r) => (
        <div key={r.label} className="flex items-center gap-2 py-0.5">
          {r.color && <span className="w-3 h-0.5 rounded-full flex-shrink-0" style={{ background: r.color }} />}
          <span className="font-semibold tabular-nums">{r.value}</span>
          <span className="text-foreground/60">{r.label}</span>
        </div>
      ))}
    </div>
  );
}

/** Two- or three-way switch (Amount / Items, All / Physical / Digital). */
export function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex p-1 rounded-xl bg-foreground/5 border border-foreground/10 text-sm">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={`px-3 py-1 rounded-lg font-medium transition-colors ${value === o.value ? "bg-background shadow-sm text-foreground" : "text-foreground/60 hover:text-foreground"}`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
