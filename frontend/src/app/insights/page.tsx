"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { fetchApi, errorMessage } from "@/lib/api";
import { useT, useLocale } from "@/lib/i18n";
import { CATEGORIES, toCard } from "@/lib/media";
import { MediaInsights, MediaItem } from "@/types/media";
import { MediaItemProps } from "@/components/MediaCard";
import { ItemModal } from "@/components/ItemModal";
import { FilterPanel, inputClass } from "@/components/ui";
import { useCurrency, useSettingsStore } from "@/store/settingsStore";
import { CHART_CSS, Segmented, isOtherKey, moneyFormatter, seriesColors, useKeyLabel } from "@/components/insights/chartTheme";
import { DrillTrail, TrailChip } from "@/components/insights/DrillTrail";
import { SplitDonut } from "@/components/insights/SplitDonut";
import { TimelineChart } from "@/components/insights/TimelineChart";
import { CopySplit, TopStores } from "@/components/insights/StoresAndCopy";
import { TopItems } from "@/components/insights/TopItems";

type Copy = "" | "physical" | "digital";
interface Filters {
  mediaType: string;
  platform: string;
  store: string;
  year: string;
  copy: Copy;
}
const NO_FILTERS: Filters = { mediaType: "", platform: "", store: "", year: "", copy: "" };

export default function InsightsPage() {
  const t = useT("insights");
  const c = useT("common");
  const label = useKeyLabel();
  const locale = useLocale();
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [data, setData] = useState<MediaInsights | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [answered, setAnswered] = useState(""); // the request the shown data (or error) belongs to
  const [reload, setReload] = useState(0); // bumped by Retry and after an edit in the item modal
  const [selected, setSelected] = useState<MediaItemProps | null>(null);
  const collectionVersion = useSettingsStore((s) => s.collectionVersion);
  const storeCurrency = useCurrency();
  // A platform belongs to a category: changing the category drops it.
  const set = (patch: Partial<Filters>) =>
    setFilters((f) => ({ ...f, ...(patch.mediaType !== undefined && patch.mediaType !== f.mediaType ? { platform: "" } : {}), ...patch }));

  const request = `${filters.mediaType}|${filters.platform}|${filters.store}|${filters.year}|${filters.copy}|${reload}|${collectionVersion}`;
  const isFetching = answered !== request;

  useEffect(() => {
    let stale = false; // a slower answer for older filters must not overwrite the newer one
    const qs = new URLSearchParams();
    if (filters.mediaType) qs.set("media_type", filters.mediaType);
    if (filters.platform) qs.set("platform", filters.platform);
    if (filters.store) qs.set("store", filters.store);
    if (filters.year) qs.set("year", filters.year);
    if (filters.copy) qs.set("copy", filters.copy);
    fetchApi<MediaInsights>(`/api/analytics/insights${qs.size ? `?${qs}` : ""}`)
      .then((res) => !stale && (setData(res), setError(null)))
      .catch((err) => !stale && setError(errorMessage(err) || t.loadFailed))
      .finally(() => !stale && setAnswered(request));
    return () => {
      stale = true;
    };
  }, [filters, reload, collectionVersion, request, t.loadFailed]);

  const money = moneyFormatter(data?.currency_symbol || storeCurrency, locale);
  const palette = useMemo(
    () => (data ? seriesColors(data.split_by, [...data.split.map((s) => s.key), ...data.timeline.keys], filters.mediaType || undefined) : null),
    [data, filters.mediaType]
  );
  // The year list ignores the year filter, but keep a chosen year selectable after a category switch.
  const years = useMemo(() => {
    const ys = (data?.years ?? []).map(String);
    return filters.year && !ys.includes(filters.year) ? [...ys, filters.year].sort() : ys;
  }, [data, filters.year]);
  const canDrill = (key: string) =>
    !isOtherKey(key) && (data?.split_by !== "media_type" || CATEGORIES.some((c) => c.mediaType === key));
  const drill = (key: string) => {
    const by = data?.split_by;
    if (by) set(by === "media_type" ? { mediaType: key } : { [by]: key });
  };
  const all: (TrailChip & { on: string })[] = [
    { id: "mediaType", label: label(filters.mediaType), on: filters.mediaType, clear: { mediaType: "", platform: "" } },
    { id: "platform", label: filters.platform, on: filters.platform, clear: { platform: "" } },
    { id: "store", label: filters.store, on: filters.store, clear: { store: "" } },
    { id: "year", label: filters.year, on: filters.year, clear: { year: "" } },
    { id: "copy", label: filters.copy === "digital" ? c.digital : c.physical, on: filters.copy, clear: { copy: "" } },
  ];
  const trail = all.filter((c) => c.on);
  const filtersActive = trail.length > 0;
  const activeCount = trail.length;
  const summary = trail.map((c) => c.label).join(" · ");
  const tot = data?.totals;

  const chip = (active: boolean) =>
    `px-3 py-1.5 rounded-full text-sm font-medium border transition-colors ${
      active ? "bg-primary text-primary-foreground border-primary" : "border-foreground/10 bg-foreground/5 text-foreground/70 hover:text-foreground"
    }`;

  return (
    <div className="insights flex flex-col gap-6 max-w-7xl mx-auto w-full pb-20">
      <style>{CHART_CSS}</style>
      <header className="flex flex-col gap-2 pt-4 md:pt-8 text-primary">
        <h1 className="text-3xl md:text-5xl font-bold tracking-tight">{t.title}</h1>
        <p className="text-foreground/60 text-lg">{t.subtitle}</p>
      </header>

      <DrillTrail chips={trail} onRemove={(patch) => set(patch as Partial<Filters>)} onReset={() => setFilters(NO_FILTERS)} />

      <FilterPanel activeCount={activeCount} summary={summary}>
      <div className="flex flex-col lg:flex-row lg:items-center gap-3 pt-1">
        <div className="flex flex-wrap gap-2" role="group" aria-label={t.category}>
          <button type="button" aria-pressed={!filters.mediaType} onClick={() => set({ mediaType: "" })} className={chip(!filters.mediaType)}>
            {c.all}
          </button>
          {CATEGORIES.map((cat) => (
            <button key={cat.slug} type="button" aria-pressed={filters.mediaType === cat.mediaType} onClick={() => set({ mediaType: cat.mediaType })} className={chip(filters.mediaType === cat.mediaType)}>
              {c.categories[cat.slug]?.label ?? cat.label}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-3 lg:ml-auto">
          <select aria-label={t.purchaseYear} value={filters.year} onChange={(e) => set({ year: e.target.value })} className={`${inputClass} w-auto`}>
            <option value="">{t.allYears}</option>
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
          <Segmented<Copy>
            label={t.copy}
            value={filters.copy}
            onChange={(copy) => set({ copy })}
            options={[
              { value: "", label: c.all },
              { value: "physical", label: c.physical },
              { value: "digital", label: c.digital },
            ]}
          />
          {filtersActive && (
            <button type="button" onClick={() => setFilters(NO_FILTERS)} className="text-sm text-foreground/50 underline underline-offset-2 hover:text-primary transition-colors">
              {c.clearFilters}
            </button>
          )}
        </div>
      </div>
      </FilterPanel>

      {error && (
        <div className="p-4 rounded-3xl bg-red-500/10 border border-red-500/20 text-red-500 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <AlertCircle className="w-5 h-5 flex-shrink-0" />
            <p className="text-sm font-medium">{error}</p>
          </div>
          <button
            onClick={() => setReload((n) => n + 1)}
            className="px-4 py-2 bg-red-500/20 hover:bg-red-500/30 rounded-xl text-xs font-bold flex items-center gap-2 transition-colors flex-shrink-0"
          >
            <RefreshCw className="w-4 h-4" /> {c.retry}
          </button>
        </div>
      )}

      {!data && isFetching && (
        <div className="py-20 flex flex-col items-center justify-center gap-3 opacity-60">
          <RefreshCw className="w-8 h-8 animate-spin text-primary" />
          <p className="font-semibold">{t.loadingInsights}</p>
        </div>
      )}

      {data && tot && palette && (
        // A refetch keeps the previous render, dimmed: no spinner, no layout jump.
        <div className={`flex flex-col gap-6 transition-opacity ${isFetching ? "opacity-60" : ""}`} aria-busy={isFetching}>
          <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Kpi label={t.totalSpent} value={money(tot.spent)} />
            <Kpi label={t.items} value={tot.items.toLocaleString(locale)} sub={t.pricedFree(tot.priced, tot.free)} />
            <Kpi label={t.averagePrice} value={money(tot.average)} />
            <Kpi label={t.medianPrice} value={money(tot.median)} />
          </section>
          {tot.priced < tot.items && (
            <p className="-mt-3 text-sm text-foreground/50">
              {t.coverage(tot.priced, tot.items - tot.priced)}
            </p>
          )}

          {tot.items === 0 ? (
            <div className="glass-panel rounded-3xl py-16 px-6 flex flex-col items-center gap-3 text-center">
              <p className="text-foreground/60">{t.noItems}</p>
              {filtersActive && (
                <button type="button" onClick={() => setFilters(NO_FILTERS)} className="px-4 py-2 rounded-xl bg-foreground/5 hover:bg-foreground/10 text-sm font-medium transition-colors">
                  {c.clearFilters}
                </button>
              )}
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
                <SplitDonut data={data} color={palette.color} money={money} canDrill={canDrill} onDrill={drill} className="lg:col-span-2" />
                <TimelineChart data={data} year={filters.year} color={palette.color} stack={palette.stack} money={money} onPickYear={(year) => set({ year })} className="lg:col-span-3" />
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
                <TopStores rows={data.by_store} money={money} selected={filters.store} onPick={(store) => set({ store })} className="lg:col-span-3" />
                <CopySplit rows={data.by_copy} money={money} selected={filters.copy} onPick={(copy) => set({ copy })} className="lg:col-span-2 self-start" />
              </div>
              <TopItems items={data.top_items} money={money} onOpen={(item) => setSelected(toCard(item as MediaItem))} />
            </>
          )}
        </div>
      )}

      <ItemModal item={selected} isOpen={!!selected} onClose={() => setSelected(null)} onChanged={() => setReload((n) => n + 1)} />
    </div>
  );
}

function Kpi({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="glass-panel p-5 rounded-3xl flex flex-col gap-1 min-w-0">
      <span className="text-sm text-foreground/60 font-medium">{label}</span>
      <span className="text-2xl md:text-3xl font-bold tracking-tight truncate">{value}</span>
      {sub && <span className="text-xs text-foreground/50">{sub}</span>}
    </div>
  );
}
