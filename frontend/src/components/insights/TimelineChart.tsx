"use client";

import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Rectangle, BarShapeProps } from "recharts";
import { MediaInsights } from "@/types/media";
import { useT, useLocale } from "@/lib/i18n";
import { ChartCard, Money, TooltipBox, useKeyLabel } from "./chartTheme";

type Point = MediaInsights["timeline"]["points"][number];

interface Props {
  data: MediaInsights;
  year: string;
  color: (key: string) => string;
  stack: (keys: string[]) => string[];
  money: Money;
  onPickYear: (year: string) => void;
  className?: string;
}

const GAP = 2; // surface gap between stacked segments
const tick = { fill: "var(--chart-muted)", fontSize: 12 };

const periodLabel = (p: string, locale: string) =>
  p.length === 7 ? new Date(`${p}-01T00:00:00`).toLocaleDateString(locale, { month: "short" }) : p;

/** Spend per year (or per month inside one year), stacked by the same keys and colours as the donut. */
export function TimelineChart({ data, year, color, stack, money, onPickYear, className }: Props) {
  const t = useT("insights");
  const c = useT("common");
  const label = useKeyLabel();
  const locale = useLocale();
  const { granularity, points } = data.timeline;
  const keys = stack(data.timeline.keys);
  const byYear = granularity === "year";
  const topKey = (p: Point) => [...keys].reverse().find((k) => (p.spent[k] ?? 0) > 0);
  const total = (p: Point) => Object.values(p.spent).reduce((sum, v) => sum + v, 0);
  const legend = keys.filter((k) => points.some((p) => (p.spent[k] ?? 0) > 0));

  // Only the top segment of a column gets the rounded end; the others leave a gap above them.
  const shapeFor = (key: string) =>
    function Segment(props: BarShapeProps) {
      const isTop = topKey(props.payload as Point) === key;
      const h = isTop ? props.height : Math.max(0, props.height - GAP);
      return <Rectangle {...props} y={props.y + (props.height - h)} height={h} radius={isTop ? [4, 4, 0, 0] : 0} />;
    };

  return (
    <ChartCard className={className} title={byYear ? t.spentPerYear : t.spentPerMonth(year)}>
      {points.length === 0 ? (
        <p className="py-10 text-center text-sm text-foreground/50">{t.noDated}</p>
      ) : (
        <>
          <div className="h-64 -ml-2">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={points}
                margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
                onClick={(state) => {
                  const p = typeof state.activeTooltipIndex === "number" ? points[state.activeTooltipIndex] : undefined;
                  if (byYear && p) onPickYear(p.period);
                }}
                style={{ cursor: byYear ? "pointer" : undefined }}
              >
                <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
                <XAxis dataKey="period" tickFormatter={(p: string) => periodLabel(p, locale)} tick={tick} tickLine={false} axisLine={{ stroke: "var(--chart-grid)" }} minTickGap={8} />
                <YAxis tick={tick} tickLine={false} axisLine={false} width={56} tickFormatter={(v: number) => `${data.currency_symbol}${v.toLocaleString(locale)}`} />
                <Tooltip
                  cursor={{ fill: "var(--panel-border)" }}
                  content={({ active, payload }) => {
                    const p = active ? (payload?.[0]?.payload as Point | undefined) : undefined;
                    if (!p) return null;
                    const rows = [...keys]
                      .reverse()
                      .filter((k) => (p.spent[k] ?? 0) > 0)
                      .map((k) => ({ color: color(k), label: label(k), value: money(p.spent[k]) }));
                    const title = `${byYear ? p.period : periodLabel(p.period, locale) + " " + year} · ${money(total(p))} · ${c.items(p.items)}`;
                    return <TooltipBox title={title} rows={rows} />;
                  }}
                />
                {keys.map((k) => (
                  <Bar key={k} name={k} stackId="spent" dataKey={(p: Point) => p.spent[k] ?? 0} fill={color(k)} maxBarSize={24} shape={shapeFor(k)} isAnimationActive={false} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
          {legend.length > 1 && (
            <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-foreground/70">
              {legend.map((k) => (
                <li key={k} className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-sm" style={{ background: color(k) }} />
                  {label(k)}
                </li>
              ))}
            </ul>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-foreground/50">
            <span>{byYear ? t.clickYear : ""}</span>
            {data.totals.undated > 0 && <span>{t.undated(data.totals.undated)}</span>}
          </div>
          <details className="text-sm">
            <summary className="cursor-pointer text-foreground/60 hover:text-foreground w-fit">{t.showTable}</summary>
            <div className="mt-2 max-h-64 overflow-y-auto">
              <table className="w-full tabular-nums">
                <thead className="text-xs text-foreground/50 text-left">
                  <tr>
                    <th className="font-medium py-1">{byYear ? t.year : t.month}</th>
                    <th className="font-medium py-1 text-right">{t.items}</th>
                    <th className="font-medium py-1 text-right">{t.spent}</th>
                  </tr>
                </thead>
                <tbody>
                  {points.map((p) => (
                    <tr key={p.period} className="border-t border-foreground/5">
                      <td className="py-1">{byYear ? p.period : periodLabel(p.period, locale)}</td>
                      <td className="py-1 text-right">{p.items}</td>
                      <td className="py-1 text-right">{money(total(p))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </ChartCard>
  );
}
