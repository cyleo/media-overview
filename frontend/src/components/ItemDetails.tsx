import { Calendar, Tag, Layers, MapPin, Banknote, Store, Award, PackageCheck, FileText, Mail, Archive, User, ExternalLink, type LucideIcon } from "lucide-react";
import { MediaItemProps } from "./MediaCard";
import { ContentEntry, ItemSource, MediaItem } from "@/types/media";
import { assetUrl } from "@/lib/media";
import { formatMoney, useLocale, useT } from "@/lib/i18n";

/** Read-only header block: score, link and the fact list, then the summary. */
export function ItemDetails({ shown, full, currency }: { shown: MediaItemProps; full: MediaItem | null; currency: string }) {
  const t = useT("item");
  const c = useT("common");
  const locale = useLocale();
  const details: { icon?: LucideIcon; label: string; value?: string | number | null; accent?: string }[] = [
    { icon: User, label: shown.category === "Music" ? t.artist : t.author, value: shown.creator },
    { icon: Calendar, label: t.year, value: shown.year },
    { icon: Layers, label: t.category, value: c.mediaTypes[shown.category] ?? shown.category },
    { icon: Tag, label: t.format, value: shown.platform },
    { icon: MapPin, label: t.location, value: shown.locationName, accent: "text-primary" },
    { icon: Banknote, label: t.price, value: shown.purchasePrice != null ? formatMoney(currency, locale, shown.purchasePrice) : null, accent: "text-green-500" },
    { icon: Banknote, label: t.valueNow, value: full?.current_value != null ? formatMoney(currency, locale, full.current_value) : null },
    { icon: Award, label: t.edition, value: shown.edition },
    { icon: PackageCheck, label: t.condition, value: shown.completeness ? c.completeness[shown.completeness] || shown.completeness : null },
    { label: t.account, value: shown.account },
    { icon: Store, label: t.store, value: shown.store },
  ].filter((d) => d.value != null && d.value !== "");

  return (
    <>
      <div className="flex flex-wrap items-center gap-4 border-b border-foreground/10 pb-6">
        {shown.rating != null && (
          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center justify-center min-w-[2.25rem] h-9 px-2 rounded-xl font-bold text-base text-white ${
                shown.rating >= 75 ? "bg-emerald-600" : shown.rating >= 50 ? "bg-amber-500" : "bg-red-500"
              }`}
            >
              {shown.rating}
            </span>
            <span className="text-[10px] text-foreground/50 font-bold uppercase tracking-wider">{t.score}</span>
          </div>
        )}
        {shown.externalUrl && (
          <a
            href={shown.externalUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-foreground/5 hover:bg-foreground/10 text-xs font-semibold text-primary transition-colors"
          >
            {t.moreInfo} <ExternalLink className="w-3.5 h-3.5" />
          </a>
        )}
        {details.map(({ icon: Icon, label, value, accent }) => (
          <div key={label} className="flex items-center gap-2">
            {Icon && <Icon className={`w-4 h-4 ${accent || "text-foreground/50"}`} />}
            <div className="flex flex-col">
              <span className="text-[10px] text-foreground/50 font-bold uppercase tracking-wider">{label}</span>
              <span className={`font-semibold text-base ${accent || ""}`}>{value}</span>
            </div>
          </div>
        ))}
      </div>
      {shown.summary && <p className="text-sm text-foreground/75 leading-relaxed">{shown.summary}</p>}
    </>
  );
}

/** Box-set contents, purchases with receipts and own photos; shown while viewing and while editing. */
export function ItemExtras({ shown, contents, sources, currency, isSaving, save }: {
  shown: MediaItemProps;
  contents: ContentEntry[];
  sources: ItemSource[];
  currency: string;
  isSaving: boolean;
  save: (change: Partial<MediaItem>) => Promise<unknown>;
}) {
  const t = useT("item");
  const locale = useLocale();
  // Purchases with a receipt or the original mail (Paperless sync); photos and manual entries have neither.
  const purchases = sources.filter((s) => s.receipt_url || s.mail_url || s.mail_archive_url);
  const photos = Array.from(new Set(sources.map((s) => s.image_url).filter((u): u is string => !!u && !(shown.imageUrl || "").endsWith(u))));

  return (
    <>
      {contents.length > 0 && (
        <div className="w-full text-left">
          <div className="flex items-baseline justify-between mb-1">
            <h3 className="text-sm font-bold">{t.contents}</h3>
            <span className="text-xs text-foreground/50">
              {t.filmsOwned(contents.filter((c) => c.owned).length, contents.length)}
            </span>
          </div>
          {contents.some((c) => !c.owned) && (
            <p className="text-xs text-amber-500 mb-2">
              {t.missing(contents.filter((c) => !c.owned).map((c) => c.title).join(", "))}
            </p>
          )}
          <details className="rounded-xl bg-foreground/5 border border-foreground/10">
            <summary className="cursor-pointer px-3 py-2 text-xs font-semibold text-foreground/70">
              {t.untick}
            </summary>
            <ul className="px-3 pb-2 max-h-64 overflow-y-auto">
              {contents.map((c, idx) => (
                <li key={`${c.title}-${c.year}`}>
                  <label className="flex items-center gap-3 py-2 text-sm cursor-pointer">
                    {/* Disabled while saving: each PUT sends the whole list, so overlapping taps could land out of order. */}
                    <input
                      type="checkbox"
                      checked={c.owned}
                      disabled={isSaving}
                      onChange={() => save({ contents: contents.map((x, i) => (i === idx ? { ...x, owned: !x.owned } : x)) })}
                      className="w-5 h-5 accent-primary flex-shrink-0"
                    />
                    <span className={c.owned ? "" : "text-foreground/40 line-through"}>{c.title}</span>
                    {c.year && <span className="ml-auto text-xs text-foreground/40">{c.year}</span>}
                  </label>
                </li>
              ))}
            </ul>
          </details>
        </div>
      )}

      {purchases.length > 0 && (
        <div className="flex flex-col gap-2">
          <span className="text-[10px] text-foreground/50 font-bold uppercase tracking-wider">{t.purchases}</span>
          {purchases.map((p) => (
            <div key={p.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-foreground/5 border border-foreground/10 px-3 py-2 text-sm">
              <span className="font-semibold">{p.store || t.unknownStore}</span>
              {p.purchase_date && (
                <span className="text-foreground/60">
                  {new Date(p.purchase_date).toLocaleDateString(locale, { day: "numeric", month: "short", year: "numeric" })}
                </span>
              )}
              {p.purchase_price != null && <span className="text-foreground/60">{formatMoney(currency, locale, p.purchase_price)}</span>}
              <span className="ml-auto flex gap-2">
                <PurchaseLink href={p.receipt_url} icon={FileText} label={t.receipt} />
                {/* Gmail on a phone (web or app) ignores the search in the link and just opens the inbox: desktop only. */}
                <PurchaseLink href={p.mail_url} icon={Mail} label={t.gmail} className="[@media(hover:none)]:hidden" />
                <PurchaseLink href={p.mail_archive_url} icon={Archive} label={t.archive} />
              </span>
            </div>
          ))}
        </div>
      )}

      {photos.length > 0 && (
        <div className="flex flex-col gap-3">
          <span className="text-[10px] text-foreground/50 font-bold uppercase tracking-wider">{t.yourPhotos}</span>
          <div className="flex flex-wrap gap-3">
            {photos.map((u) => (
              <a key={u} href={assetUrl(u)} target="_blank" rel="noopener noreferrer">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={assetUrl(u)} alt={t.ownPhoto} className="h-24 w-24 rounded-xl object-cover border border-foreground/10" />
              </a>
            ))}
          </div>
        </div>
      )}

    </>
  );
}

function PurchaseLink({ href, icon: Icon, label, className = "" }: { href?: string | null; icon: LucideIcon; label: string; className?: string }) {
  if (!href) return null;
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={`inline-flex items-center gap-1 rounded-lg bg-foreground/10 hover:bg-foreground/20 px-2.5 py-1 text-xs font-medium transition-colors ${className}`}
    >
      <Icon className="w-3.5 h-3.5" />
      {label}
    </a>
  );
}
