"use client";

import { useState } from "react";
import { ResponsiveContainer, PieChart, Pie, Cell, Tooltip } from "recharts";
import { MediaInsights } from "@/types/media";
import { useT, useLocale } from "@/lib/i18n";
import { ChartCard, Money, Segmented, TooltipBox, pct, useKeyLabel } from "./chartTheme";

type Metric = "spent" | "items";

interface Props {
  data: MediaInsights;
  color: (key: string) => string;
  money: Money;
  /** True when a slice can drill down (a real category, platform or store, never a bucket). */
  canDrill: (key: string) => boolean;
  onDrill: (key: string) => void;
  className?: string;
}

/** Part-to-whole per category, platform or store, with a legend that carries every value as text. */
export function SplitDonut({ data, color, money, canDrill, onDrill, className }: Props) {
  const t = useT("insights");
    const label = useKeyLabel();
  const locale = useLocale();
  const [metric, setMetric] = useState<Metric>("spent");
  const rows = data.split.filter((s) => s[metric] > 0);
  const total = rows.reduce((sum, s) => sum + s[metric], 0);
  const fmt = (v: number) => (metric === "spent" ? money(v) : v.toLocaleString(locale));
  const by = data.split_by === "media_type" ? "category" : data.split_by;

  return (
    <ChartCard
      className={className}
      title={metric === "spent" ? t.spentPer(t.by[by] ?? by) : t.itemsPer(t.by[by] ?? by)}
      action={
        <Segmented
          label={t.measure}
          value={metric}
          onChange={setMetric}
          options={[
            { value: "spent", label: t.amount },
            { value: "items", label: t.items },
          ]}
        />
      }
    >
      {rows.length === 0 ? (
        <p className="py-10 text-center text-sm text-foreground/50">{t.noPriced}</p>
      ) : (
        <div className="flex flex-col 2xl:flex-row items-center gap-6">
          {/* Legend under the donut: beside it, the card (2 of 5 columns) left the names no room (2026-11-29). */}
          <div className="relative w-52 h-52 flex-shrink-0">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={rows} dataKey={metric} nameKey="key" innerRadius="62%" outerRadius="100%" paddingAngle={1.5} cornerRadius={4} stroke="none" isAnimationActive={false}>
                  {rows.map((s) => {
                    const drill = canDrill(s.key);
                    return (
                      <Cell key={s.key} fill={color(s.key)} cursor={drill ? "pointer" : undefined} onClick={drill ? () => onDrill(s.key) : undefined} />
                    );
                  })}
                </Pie>
                <Tooltip
                  content={({ active, payload }) => {
                    const s = active && payload?.[0]?.payload;
                    if (!s) return null;
                    const extra = metric === "spent" && s.priced < s.items ? [{ label: t.pricedOfItems(s.priced, s.items), value: "" }] : [];
                    return <TooltipBox rows={[{ color: color(s.key), label: `${label(s.key)} · ${pct(s[metric], total)}`, value: fmt(s[metric]) }, ...extra]} />;
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
              <span className="text-xs text-foreground/50">{t.total}</span>
              <span className="text-lg font-bold tracking-tight">{fmt(total)}</span>
            </div>
          </div>

          <ul className="flex-1 w-full flex flex-col gap-1 min-w-0">
            {rows.map((s) => {
              const drill = canDrill(s.key);
              const body = (
                <>
                  <span className="w-2.5 h-2.5 rounded-sm flex-shrink-0" style={{ background: color(s.key) }} />
                  <span className="flex-1 min-w-0 text-left">
                    <span className="block truncate font-medium">{label(s.key)}</span>
                    {metric === "spent" && s.priced < s.items && (
                      <span className="block text-xs text-foreground/50">
                        {t.pricedOf(s.priced, s.items)}
                      </span>
                    )}
                  </span>
                  <span className="tabular-nums font-semibold">{fmt(s[metric])}</span>
                  <span className="tabular-nums text-foreground/50 w-10 text-right">{pct(s[metric], total)}</span>
                </>
              );
              const cls = "w-full flex items-center gap-3 px-2 py-1.5 rounded-xl text-sm";
              return (
                <li key={s.key}>
                  {drill ? (
                    <button type="button" onClick={() => onDrill(s.key)} title={t.showOnly(label(s.key))} className={`${cls} hover:bg-foreground/5 transition-colors`}>
                      {body}
                    </button>
                  ) : (
                    <div className={cls}>{body}</div>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </ChartCard>
  );
}
