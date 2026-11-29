import { MediaInsights } from "@/types/media";
import { useT } from "@/lib/i18n";
import { ChartCard, Money, isOtherKey, pct, useKeyLabel } from "./chartTheme";

/** Ranked bar list: name, amount and item count as text, the bar only shows the proportion. */
export function TopStores({ rows, money, selected, onPick, className }: { rows: MediaInsights["by_store"]; money: Money; selected: string; onPick: (store: string) => void; className?: string }) {
  const t = useT("insights");
  const c = useT("common");
  const label = useKeyLabel();
  const max = Math.max(0, ...rows.map((r) => r.spent));
  return (
    <ChartCard className={className} title={t.topStores}>
      {rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-foreground/50">{t.noStores}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {rows.map((r) => {
            const pick = !isOtherKey(r.key);
            const body = (
              <>
              <div className="flex items-baseline gap-3">
                <span className={`flex-1 min-w-0 truncate font-medium ${isOtherKey(r.key) ? "text-foreground/60" : ""}`}>{label(r.key)}</span>
                <span className="text-xs text-foreground/50 tabular-nums">{c.items(r.items)}</span>
                <span className="font-semibold tabular-nums">{money(r.spent)}</span>
              </div>
              <div className="h-2 rounded-full bg-foreground/5 overflow-hidden">
                <div
                  className="h-full rounded-full"
                  style={{ width: max > 0 ? `${(r.spent / max) * 100}%` : 0, background: isOtherKey(r.key) ? "var(--series-other)" : "var(--primary)" }}
                />
              </div>
              </>
            );
            const cls = "w-full flex flex-col gap-1 text-sm rounded-xl px-2 py-1 -mx-2";
            return (
              <li key={r.key}>
                {pick ? (
                  <button type="button" aria-pressed={selected === r.key} title={t.showOnly(label(r.key))} onClick={() => onPick(r.key)} className={`${cls} text-left transition-colors hover:bg-foreground/5 ${selected === r.key ? "bg-primary/10 ring-1 ring-primary/40" : ""}`}>
                    {body}
                  </button>
                ) : (
                  <div className={cls}>{body}</div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </ChartCard>
  );
}

// Two steps of the accent, not series colours: physical/digital is not a category.
const COPY_FILL = { physical: "var(--primary)", digital: "color-mix(in srgb, var(--primary) 40%, transparent)" } as const;

/** One whole in two parts: a thin segmented bar, the numbers in the rows under it. */
export function CopySplit({ rows, money, selected, onPick, className }: { rows: MediaInsights["by_copy"]; money: Money; selected: string; onPick: (copy: "physical" | "digital") => void; className?: string }) {
  const t = useT("insights");
  const c = useT("common");
  const COPY_LABEL = { physical: c.physical, digital: c.digital } as const;
  const spent = rows.reduce((sum, r) => sum + r.spent, 0);
  const items = rows.reduce((sum, r) => sum + r.items, 0);
  return (
    <ChartCard className={className} title={t.physicalVsDigital}>
      {items === 0 ? (
        <p className="py-6 text-center text-sm text-foreground/50">{t.nothing}</p>
      ) : (
        <>
          <div className="flex gap-0.5 h-2" role="img" aria-label={rows.map((r) => t.ofSpend(COPY_LABEL[r.key], pct(r.spent, spent))).join(", ")}>
            {rows
              .filter((r) => r.spent > 0)
              .map((r) => (
                <div key={r.key} className="h-full rounded-full" style={{ width: `${(r.spent / spent) * 100}%`, background: COPY_FILL[r.key] }} />
              ))}
          </div>
          <ul className="flex flex-col gap-2 text-sm">
            {rows.map((r) => (
              <li key={r.key}>
                <button type="button" aria-pressed={selected === r.key} title={t.showOnly(COPY_LABEL[r.key].toLowerCase())} onClick={() => onPick(r.key)} className={`w-full flex items-center gap-3 px-2 py-1 rounded-xl transition-colors hover:bg-foreground/5 ${selected === r.key ? "bg-primary/10 ring-1 ring-primary/40" : ""}`}>
                  <span className="w-2.5 h-2.5 rounded-sm flex-shrink-0" style={{ background: COPY_FILL[r.key] }} />
                  <span className="flex-1 font-medium text-left">{COPY_LABEL[r.key]}</span>
                  <span className="text-xs text-foreground/50 tabular-nums">{c.items(r.items)}</span>
                  <span className="font-semibold tabular-nums">{money(r.spent)}</span>
                  <span className="tabular-nums text-foreground/50 w-10 text-right">{pct(r.spent, spent)}</span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </ChartCard>
  );
}
