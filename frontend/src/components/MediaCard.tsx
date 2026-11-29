"use client";

import { motion } from "framer-motion";
import Image from "next/image";
import { formatMoney, useLocale, useT } from "@/lib/i18n";
import { useCurrency } from "@/store/settingsStore";
import { platformColor } from "@/lib/colors";

export interface MediaItemProps {
  id: string;
  title: string;
  platform: string;
  year?: number;
  imageUrl?: string;
  category: string;
  purchasePrice?: number;
  locationId?: string;
  locationName?: string;
  store?: string;
  edition?: string;
  completeness?: string;
  creator?: string;
  rating?: number;
  summary?: string;
  externalUrl?: string;
  account?: string;
}

interface MediaCardProps {
  item: MediaItemProps;
  onClick: (item: MediaItemProps) => void;
}

export function MediaCard({ item, onClick }: MediaCardProps) {
  const currency = useCurrency();
  const locale = useLocale();
  const c = useT("common");
  const color = platformColor(item.platform, item.category);
  return (
    <motion.button
      onClick={() => onClick(item)}
      whileHover={{ scale: 1.02, y: -4 }}
      whileTap={{ scale: 0.98 }}
      style={color ? ({ "--pc": color } as React.CSSProperties) : undefined}
      className={`group relative flex flex-col items-start w-full text-left rounded-3xl overflow-hidden shadow-sm hover:shadow-xl transition-[box-shadow,border-color] bg-foreground/5 border ${color ? "border-(color:--pc)/50 hover:border-(color:--pc)/85" : "border-foreground/10"} h-64 md:h-80`}
    >
      <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/20 to-transparent z-10 pointer-events-none" />

      {item.imageUrl ? (
        <Image
          src={item.imageUrl}
          alt={item.title}
          fill
          sizes="(max-width: 640px) 50vw, (max-width: 1024px) 33vw, 20vw"
          className="object-cover z-0 transition-transform duration-500 group-hover:scale-105"
          priority={false}
        />
      ) : (
        // No cover yet: neutral tile with the category instead of a stock photo that looks like real data
        <div className="absolute inset-0 z-0 flex items-start justify-center pt-10 bg-gradient-to-br from-primary/30 to-foreground/20">
          <span className="text-xs font-semibold uppercase tracking-widest text-white/80">{c.mediaTypes[item.category] ?? item.category}</span>
        </div>
      )}

      <div className="relative z-20 mt-auto w-full p-4 md:p-5 flex flex-col gap-1 backdrop-blur-md bg-black/30 border-t border-white/10">
        <div className="flex justify-between items-center text-xs font-semibold uppercase tracking-wider text-white/80">
          <span>{item.platform}</span>
          {item.locationName && (
            <span className="text-[10px] bg-white/20 px-2 py-0.5 rounded-full text-white backdrop-blur-sm">
              {item.locationName}
            </span>
          )}
        </div>
        <h3 className="text-white font-bold text-lg md:text-xl leading-tight line-clamp-2">
          {item.title}
        </h3>
        {item.creator && <p className="text-xs text-white/75 truncate">{item.creator}</p>}
        <div className="flex justify-between items-center text-sm text-white/70">
          <span>{item.year}</span>
          {item.purchasePrice != null && (
            <span className="font-semibold text-white/90">{formatMoney(currency, locale, item.purchasePrice)}</span>
          )}
        </div>
      </div>
    </motion.button>
  );
}
