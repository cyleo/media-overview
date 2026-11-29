"use client";

import { MediaGrid } from "@/components/MediaGrid";
import { ItemModal } from "@/components/ItemModal";
import Image from "next/image";
import { motion, AnimatePresence } from "framer-motion";
import { ResponsiveContainer, BarChart, Bar, XAxis, Tooltip } from "recharts";
import { TrendingUp, Package, Search, AlertCircle, RefreshCw, Layers } from "lucide-react";
import { useState, useEffect, useMemo } from "react";
import { formatMoney, useLocale, useT } from "@/lib/i18n";
import { fetchApi, errorMessage } from "@/lib/api";
import { useLocationNames, useSettingsStore } from "@/store/settingsStore";
import { toCard } from "@/lib/media";
import { MediaItem, MediaAnalytics } from "@/types/media";
import { MediaItemProps } from "@/components/MediaCard";

const RECENT = 18;

export default function Home() {
  const t = useT("dashboard");
  const c = useT("common");
  const locale = useLocale();
  const [searchQuery, setSearchQuery] = useState("");
  const [recent, setRecent] = useState<MediaItem[]>([]);
  const locationNames = useLocationNames();
  const items = useMemo(() => recent.map((i) => toCard(i, locationNames)), [recent, locationNames]);
  const [analytics, setAnalytics] = useState<MediaAnalytics | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // match: the film inside a box set that the query hit, shown under the box title
  const [results, setResults] = useState<{ card: MediaItemProps; match?: string }[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [showResults, setShowResults] = useState(false);
  const [selected, setSelected] = useState<MediaItemProps | null>(null);
  const [active, setActive] = useState(-1); // keyboard-highlighted result, -1 = none

  const openResult = (r: MediaItemProps) => {
    setSelected(r);
    setShowResults(false);
  };
  const onSearchKey = (e: React.KeyboardEvent<HTMLInputElement>) => {
    const n = results.length;
    if (e.key === "Escape") return e.currentTarget.blur(), setSearchQuery("");
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && n) {
      e.preventDefault();
      setShowResults(true);
      setActive((a) => (e.key === "ArrowDown" ? (a >= n - 1 ? 0 : a + 1) : a <= 0 ? n - 1 : a - 1));
    } else if (e.key === "Enter" && showResults && results[active]) {
      e.preventDefault();
      openResult(results[active].card);
    }
  };

  useEffect(() => setActive(-1), [results]);
  useEffect(() => {
    document.getElementById(`search-option-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const collectionVersion = useSettingsStore((s) => s.collectionVersion);
  useEffect(() => {
    fetchItemsAndAnalytics();
  }, [collectionVersion]);

  // Search unfolds under the box; 250 ms after the last keystroke, without reloading the dashboard.
  useEffect(() => {
    const q = searchQuery.trim();
    if (!q) {
      setResults([]);
      setIsSearching(false);
      return;
    }
    setIsSearching(true);
    let stale = false; // a slower answer for an older query must not overwrite the newer one
    const timer = setTimeout(() => {
      fetchApi<MediaItem[]>(`/api/media/?q=${encodeURIComponent(q)}`)
        .then((rows) =>
          !stale &&
          setResults(
            rows.map((r) => ({
              card: toCard(r),
              match: r.title.toLowerCase().includes(q.toLowerCase())
                ? undefined
                : r.contents?.find((c) => c.owned && c.title.toLowerCase().includes(q.toLowerCase()))?.title,
            }))
          )
        )
        .then(() => !stale && setSearchError(null))
        .catch((err) => !stale && (setResults([]), setSearchError(errorMessage(err))))
        .finally(() => !stale && setIsSearching(false));
    }, 250);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [searchQuery]);

  const fetchItemsAndAnalytics = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [mediaRes, analyticsRes] = await Promise.all([
        fetchApi<MediaItem[]>("/api/media/"),
        fetchApi<MediaAnalytics>("/api/analytics/").catch(() => null),
      ]);
      setAnalytics(analyticsRes);
      setRecent(mediaRes.slice(0, RECENT)); // the API returns newest first
    } catch (err) {
      console.error("Failed to fetch collection data", err);
      setError(errorMessage(err)); // "" shows t.connectFailed at render, so this function does not read t
    } finally {
      setIsLoading(false);
    }
  };

  const currency = analytics?.currency_symbol || "€";
  const money = (v: number) => formatMoney(currency, locale, v);
  // "–" while analytics are missing: 0.00 would read as a real total.
  const displayTotalValue = analytics ? money(analytics.total_collection_value) : "–";
  const displayTotalSpent = analytics ? money(analytics.total_spent) : "–";

  // Real spend per purchase month, last 12 months that have purchases.
  const spendData = useMemo(
    () =>
      (analytics?.spend_by_month || []).slice(-12).map((m) => ({
        ...m,
        label: new Date(`${m.month}-01`).toLocaleDateString(locale, { month: "short", year: "2-digit" }),
      })),
    [analytics, locale]
  );
  const valued = analytics?.valued_items ?? 0;

  return (
    <div className="flex flex-col gap-8 max-w-7xl mx-auto w-full pb-20">
      {/* Global Search: results fold open under the box */}
      <div className="relative z-30 w-full pt-4 md:pt-8">
        <div className="relative group">
          <Search className="absolute left-6 top-1/2 -translate-y-1/2 w-6 h-6 text-foreground/40 group-focus-within:text-primary transition-colors" />
          <input
            type="search"
            role="combobox"
            placeholder={t.searchPlaceholder}
            aria-label={t.searchLabel}
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setShowResults(true);
            }}
            onFocus={() => setShowResults(true)}
            onBlur={() => setShowResults(false)}
            onKeyDown={onSearchKey}
            aria-expanded={showResults && !!searchQuery.trim()}
            aria-controls="search-listbox"
            aria-activedescendant={showResults && active >= 0 ? `search-option-${active}` : undefined}
            className="w-full pl-16 pr-6 py-5 rounded-[2rem] bg-foreground/5 border border-foreground/10 focus:ring-4 ring-primary/20 outline-none text-xl transition-all shadow-sm"
          />
        </div>
        <AnimatePresence>
          {showResults && searchQuery.trim() && (
            <motion.div
              id="search-results"
              initial={{ opacity: 0, height: 0, y: -8 }}
              animate={{ opacity: 1, height: "auto", y: 0 }}
              exit={{ opacity: 0, height: 0, y: -8 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
              className="absolute left-0 right-0 top-full mt-2 overflow-hidden rounded-3xl border border-foreground/10 bg-background/95 backdrop-blur-xl shadow-2xl"
            >
              <ul id="search-listbox" role="listbox" aria-label={t.searchResults} className="max-h-[60vh] overflow-y-auto p-2">
                {results.map(({ card: r, match }, i) => (
                  <li key={r.id} role="presentation">
                    <button
                      id={`search-option-${i}`}
                      role="option"
                      aria-selected={i === active}
                      tabIndex={-1}
                      // mousedown keeps the input focused, so the list does not close before the click lands
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => openResult(r)}
                      className={`w-full flex items-center gap-3 p-2 rounded-2xl text-left hover:bg-foreground/5 active:bg-foreground/10 transition-colors ${i === active ? "bg-foreground/5" : ""}`}
                    >
                      <div className="w-10 h-14 flex-shrink-0 rounded-lg overflow-hidden bg-foreground/10">
                        {r.imageUrl && <Image src={r.imageUrl} alt="" width={40} height={56} className="w-full h-full object-cover" />}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="font-semibold truncate">{r.title}</div>
                        <div className="text-xs text-foreground/50 truncate">
                          {match ? t.contains(match) : [r.platform, c.mediaTypes[r.category] ?? r.category, r.year].filter(Boolean).join(" · ")}
                        </div>
                      </div>
                    </button>
                  </li>
                ))}
                {!isSearching && results.length === 0 && (
                  <li className="p-4 text-sm text-foreground/50">
                    {searchError ? t.searchFailed(searchError) : t.nothingFound(searchQuery.trim())}
                  </li>
                )}
                {isSearching && results.length === 0 && (
                  <li className="p-4 text-sm text-foreground/50 flex items-center gap-2">
                    <RefreshCw className="w-4 h-4 animate-spin" /> {t.searching}
                  </li>
                )}
              </ul>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {error !== null && (
        <div className="p-4 rounded-3xl bg-red-500/10 border border-red-500/20 text-red-500 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <AlertCircle className="w-5 h-5 flex-shrink-0" />
            <p className="text-sm font-medium">{error || t.connectFailed}</p>
          </div>
          <button
            onClick={fetchItemsAndAnalytics}
            className="px-4 py-2 bg-red-500/20 hover:bg-red-500/30 rounded-xl text-xs font-bold flex items-center gap-2 transition-colors"
          >
            <RefreshCw className="w-4 h-4" /> {c.retry}
          </button>
        </div>
      )}

      {/* Financial Overview Cards */}
      <section className="grid grid-cols-1 md:grid-cols-2 gap-6 mt-4 md:mt-8">
        <div className="glass-panel p-6 rounded-3xl flex flex-col gap-4 relative overflow-hidden group">
          <div className="relative z-10 flex justify-between items-start">
            <div className="flex flex-col">
              <span className="text-foreground/60 font-medium">
                {t.totalValue}{analytics?.digital_items ? t.physicalSuffix : ""}
              </span>
              <span className="text-4xl font-bold mt-1 tracking-tight text-foreground">{displayTotalValue}</span>
            </div>
            <div className="w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center text-primary">
              <Package className="w-6 h-6" />
            </div>
          </div>
          <div className="relative z-10 mt-auto flex flex-col gap-1">
            <span className="flex items-center gap-2 text-green-600 dark:text-green-400 font-medium">
              <TrendingUp className="w-4 h-4" /> {t.totalSpent(displayTotalSpent)}
            </span>
            {!!analytics?.digital_items && (
              <span className="text-xs text-foreground/60">
                {t.physicalDigital(
                  money(analytics.physical_spent ?? 0),
                  money(analytics.digital_spent ?? 0),
                  Object.entries(analytics.digital_by_account ?? {})
                    .map(([acc, n]) => `${acc}: ${n}`)
                    .join(", "),
                )}
              </span>
            )}
            {analytics && valued < (analytics.physical_items ?? analytics.total_items) && (
              <span className="text-xs text-foreground/50">
                {valued === 0
                  ? t.noValues
                  : t.someValued((analytics.physical_items ?? analytics.total_items) - valued, analytics.physical_items ?? analytics.total_items)}
              </span>
            )}
          </div>
        </div>

        <div className="glass-panel p-6 rounded-3xl flex flex-col gap-4 relative overflow-hidden group min-h-[160px]">
          <div className="relative z-10 flex justify-between items-start mb-2">
            <div className="flex flex-col">
              <span className="text-foreground/60 font-medium">{t.spentPerMonth}</span>
              <span className="text-3xl font-bold tracking-tight text-foreground">
                {t.itemsCount(analytics?.total_items ?? "–")}
              </span>
              {!!analytics?.undated_items && (
                <span className="text-xs text-foreground/50">{t.withoutDate(analytics.undated_items)}</span>
              )}
            </div>
            <div className="w-12 h-12 rounded-full bg-primary/10 flex items-center justify-center text-primary">
              <Layers className="w-6 h-6" />
            </div>
          </div>
          {spendData.length > 0 && (
            <div className="h-32 -mx-2">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={spendData}>
                  <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={11} />
                  <Tooltip
                    cursor={{ fill: "var(--panel-border)" }}
                    formatter={(v) => [money(Number(v)), t.spent]}
                  />
                  <Bar dataKey="spent" fill="var(--primary)" radius={[6, 6, 0, 0]} maxBarSize={32} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </section>

      <section className="flex flex-col gap-4 mt-4">
        <h2 className="text-2xl font-bold tracking-tight">{t.recentlyAdded}</h2>
        {/* Spinner only on the first load: a refetch after an edit must not unmount the grid and its open modal. */}
        {isLoading && items.length === 0 ? (
          <div className="py-20 flex flex-col items-center justify-center gap-3 opacity-60">
            <RefreshCw className="w-8 h-8 animate-spin text-primary" />
            <p className="font-semibold">{t.loadingCollection}</p>
          </div>
        ) : (
          <MediaGrid items={items} onChanged={fetchItemsAndAnalytics} />
        )}
      </section>

      <ItemModal item={selected} isOpen={!!selected} onClose={() => setSelected(null)} onChanged={fetchItemsAndAnalytics} />
    </div>
  );
}
