import { ChevronRight, X } from "lucide-react";
import { useT } from "@/lib/i18n";

export interface TrailChip {
  id: string;
  label: string;
  /** Filter values to reset when this chip is removed. */
  clear: Record<string, string>;
}

/** Always-visible breadcrumb of the active drill-down: "All items" resets, each chip removes one filter. */
export function DrillTrail({ chips, onRemove, onReset }: { chips: TrailChip[]; onRemove: (patch: Record<string, string>) => void; onReset: () => void }) {
  const t = useT("insights");
  if (chips.length === 0) return <p className="-mt-3 text-sm text-foreground/50">{t.hint}</p>;
  return (
    <nav aria-label={t.drillDown} className="flex flex-wrap items-center gap-2 -mt-2">
      <button type="button" onClick={onReset} className="text-sm font-medium text-foreground/60 hover:text-primary transition-colors">
        {t.allItems}
      </button>
      {chips.map((c) => (
        <span key={c.id} className="flex items-center gap-2">
          <ChevronRight className="w-4 h-4 text-foreground/30" aria-hidden />
          <span className="inline-flex items-center gap-1 pl-3 pr-1.5 py-1 rounded-full text-sm font-medium bg-primary/10 text-primary border border-primary/20">
            {c.label}
            <button type="button" aria-label={t.remove(c.label)} onClick={() => onRemove(c.clear)} className="p-0.5 rounded-full hover:bg-primary/20 transition-colors">
              <X className="w-3.5 h-3.5" />
            </button>
          </span>
        </span>
      ))}
    </nav>
  );
}
