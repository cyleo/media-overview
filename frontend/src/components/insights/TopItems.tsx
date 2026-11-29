import Image from "next/image";
import { MediaInsights } from "@/types/media";
import { assetUrl } from "@/lib/media";
import { platformColor } from "@/lib/colors";
import { useT, useLocale } from "@/lib/i18n";
import { ChartCard, Money } from "./chartTheme";

type TopItem = MediaInsights["top_items"][number];


/** The most expensive purchases; a click opens the item. */
export function TopItems({ items, money, onOpen }: { items: TopItem[]; money: Money; onOpen: (item: TopItem) => void }) {
  const t = useT("insights");
  const locale = useLocale();
  const formatDate = (d?: string | null) =>
    d ? new Date(`${d.slice(0, 10)}T00:00:00`).toLocaleDateString(locale, { day: "numeric", month: "short", year: "numeric" }) : t.noDate;
  return (
    <ChartCard title={t.mostExpensive}>
      {items.length === 0 ? (
        <p className="py-6 text-center text-sm text-foreground/50">{t.noPriced}</p>
      ) : (
        <ol className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-1">
          {items.map((item, i) => {
            const src = assetUrl(item.image_url);
            const dot = platformColor(item.platform, item.media_type);
            return (
              <li key={item.id ?? i}>
                <button
                  type="button"
                  onClick={() => onOpen(item)}
                  className="w-full flex items-center gap-3 p-2 rounded-2xl text-left hover:bg-foreground/5 active:bg-foreground/10 transition-colors"
                >
                  <span className="w-5 text-right text-xs text-foreground/40 tabular-nums">{i + 1}</span>
                  <div className="w-10 h-14 flex-shrink-0 rounded-lg overflow-hidden bg-foreground/10">
                    {src && <Image src={src} alt="" width={40} height={56} className="w-full h-full object-cover" />}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold truncate">{item.title}</div>
                    <div className="text-xs text-foreground/50 truncate flex items-center gap-1.5">
                      {dot && <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: dot }} />}
                      <span className="truncate">{[item.platform, formatDate(item.purchase_date)].filter(Boolean).join(" · ")}</span>
                    </div>
                  </div>
                  <span className="font-semibold tabular-nums">{money(item.purchase_price)}</span>
                </button>
              </li>
            );
          })}
        </ol>
      )}
    </ChartCard>
  );
}
