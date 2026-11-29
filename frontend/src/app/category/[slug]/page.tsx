"use client";

import { useState, useMemo, useEffect, useSyncExternalStore } from "react";
import { notFound, useParams } from "next/navigation";
import { MediaGrid } from "@/components/MediaGrid";
import { FilterBar, FilterValues } from "@/components/FilterBar";
import { fetchApi, errorMessage } from "@/lib/api";
import { CATEGORIES, toCard } from "@/lib/media";
import { MediaItem } from "@/types/media";
import { DEFAULT_SORT, SortKey, isSortKey, sortItems } from "@/lib/sort";
import { useLocale, useT } from "@/lib/i18n";
import { useCurrency, useLocationNames, useSettingsStore } from "@/store/settingsStore";

const sortListeners = new Set<() => void>();
const subscribeSort = (cb: () => void) => {
  sortListeners.add(cb);
  return () => void sortListeners.delete(cb);
};

export default function CategoryPage() {
  const { slug } = useParams<{ slug: string }>();
  const t = useT("category");
  const c = useT("common");
  const locale = useLocale();
  const cat = CATEGORIES.find((c) => c.slug === slug);
  const [searchQuery, setSearchQuery] = useState("");
  const [chosen, setChosen] = useState<FilterValues>({ platform: "", copy: "", store: "", price: "" });
  const [rows, setRows] = useState<MediaItem[] | null>(null); // null = not loaded yet
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0); // bumped after an edit or delete in the item modal
  const collectionVersion = useSettingsStore((s) => s.collectionVersion);
  const locationNames = useLocationNames();
  const currency = useCurrency();
  const sortStorageKey = `media-overview:sort:${slug}`;

  // The remembered sort lives in localStorage; useSyncExternalStore keeps SSR and hydration consistent.
  const savedSort = useSyncExternalStore(
    subscribeSort,
    () => {
      try {
        return localStorage.getItem(sortStorageKey);
      } catch {
        return null;
      }
    },
    () => null,
  );
  const sort: SortKey = isSortKey(savedSort) ? savedSort : DEFAULT_SORT;
  const setSort = (next: SortKey) => {
    try {
      localStorage.setItem(sortStorageKey, next);
    } catch {}
    sortListeners.forEach((l) => l());
  };

  useEffect(() => {
    if (!cat) return;
    let stale = false; // typing fast: ignore answers for older queries
    const timer = setTimeout(() => {
      const q = searchQuery.trim() ? `&q=${encodeURIComponent(searchQuery.trim())}` : "";
      fetchApi<MediaItem[]>(`/api/media/?media_type=${cat.mediaType}${q}`)
        .then((data) => !stale && (setRows(data), setError(null)))
        .catch((err) => !stale && setError(errorMessage(err)));
    }, 250);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [cat, searchQuery, reload, collectionVersion]);

  const options = useMemo(() => {
    const all = rows ?? [];
    const distinct = (vals: (string | null | undefined)[]) =>
      Array.from(new Set(vals.filter((v): v is string => !!v))).sort((x, y) => x.localeCompare(y, undefined, { sensitivity: "base" }));
    const digital = all.filter((i) => i.completeness === "digital").length;
    const priced = all.filter((i) => i.purchase_price != null).length;
    return {
      platforms: distinct(all.map((i) => i.platform)),
      stores: distinct(all.map((i) => i.store)),
      hasCopyChoice: digital > 0 && digital < all.length,
      hasPriceChoice: priced > 0 && priced < all.length,
    };
  }, [rows]);

  // A search can remove a chosen value from its list; then that filter no longer applies.
  const values: FilterValues = {
    platform: options.platforms.includes(chosen.platform) ? chosen.platform : "",
    store: options.stores.includes(chosen.store) ? chosen.store : "",
    copy: options.hasCopyChoice ? chosen.copy : "",
    price: options.hasPriceChoice ? chosen.price : "",
  };
  const filtersActive = Object.values(values).some(Boolean);

  const visibleRows = useMemo(() => {
    const filtered = (rows ?? []).filter(
      (i) =>
        (!values.platform || i.platform === values.platform) &&
        (!values.store || i.store === values.store) &&
        (!values.copy || (i.completeness === "digital") === (values.copy === "digital")) &&
        (!values.price || (i.purchase_price != null) === (values.price === "with")),
    );
    return sortItems(filtered, sort);
  }, [rows, values.platform, values.store, values.copy, values.price, sort]);

  const filteredItems = useMemo(() => visibleRows.map((i) => toCard(i, locationNames)), [visibleRows, locationNames]);
  const spent = visibleRows.reduce((sum, i) => sum + (i.purchase_price ?? 0), 0);
  const clearFilters = () => {
    setChosen({ platform: "", copy: "", store: "", price: "" });
    setSort(DEFAULT_SORT);
  };

  if (!cat) notFound();

  return (
    <div className="flex flex-col gap-4 max-w-7xl mx-auto w-full pb-20">
      <header className="flex flex-col gap-2 pt-4 md:pt-8 text-primary mb-4">
        <h1 className="text-3xl md:text-5xl font-bold tracking-tight">{c.categories[cat.slug].label}</h1>
        <p className="text-foreground/60 text-lg">{c.categories[cat.slug].blurb}</p>
      </header>

      <FilterBar
        searchQuery={searchQuery}
        setSearchQuery={setSearchQuery}
        values={values}
        setValue={(key, value) => setChosen((c) => ({ ...c, [key]: value }))}
        options={options}
        sort={sort}
        setSort={setSort}
      />

      {rows && (
        <div className="flex items-center gap-3 text-sm text-foreground/50 -mt-1">
          <span>
            {t.itemsSpent(
              c.items(filteredItems.length),
              `${currency}${spent.toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
            )}
          </span>
          {(filtersActive || sort !== DEFAULT_SORT) && (
            <button type="button" onClick={clearFilters} className="underline underline-offset-2 hover:text-primary transition-colors">
              {c.clearFilters}
            </button>
          )}
        </div>
      )}

      {error && <p className="p-4 rounded-2xl bg-red-500/10 border border-red-500/20 text-red-500 text-sm font-medium">{error}</p>}
      {rows && filteredItems.length === 0 && !error && (
        <p className="py-16 text-center text-foreground/50">
          {searchQuery.trim() || filtersActive ? t.nothingMatches : t.noneYet(c.categories[cat.slug].label.toLowerCase())}
        </p>
      )}
      <MediaGrid items={filteredItems} onChanged={() => setReload((n) => n + 1)} />
    </div>
  );
}
