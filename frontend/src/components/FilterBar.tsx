"use client";

import { Search, Filter, ArrowUpDown } from "lucide-react";
import { SORTS, SortKey, DEFAULT_SORT } from "@/lib/sort";
import { FilterPanel } from "@/components/ui";
import { useT } from "@/lib/i18n";

export interface FilterOptions {
  platforms: string[];
  stores: string[];
  /** Copy and price only make sense when the list holds both kinds. */
  hasCopyChoice: boolean;
  hasPriceChoice: boolean;
}

export interface FilterValues {
  platform: string;
  copy: string; // "" | "physical" | "digital"
  store: string;
  price: string; // "" | "with" | "without"
}

interface FilterBarProps {
  searchQuery: string;
  setSearchQuery: (query: string) => void;
  values: FilterValues;
  setValue: (key: keyof FilterValues, value: string) => void;
  options: FilterOptions;
  sort: SortKey;
  setSort: (sort: SortKey) => void;
}

const wrap =
  "relative border border-foreground/10 rounded-2xl bg-foreground/5 flex items-center px-4 focus-within:ring-2 ring-primary transition-all";
const selectClass = "w-full py-3 bg-transparent outline-none text-sm font-medium appearance-none cursor-pointer";

function Select({
  label, icon: Icon, value, onChange, children,
}: {
  label: string;
  icon: typeof Filter;
  value: string;
  onChange: (v: string) => void;
  children: React.ReactNode;
}) {
  return (
    <div className={`${wrap} min-w-[150px] flex-1 md:flex-none`}>
      <Icon className="w-4 h-4 text-foreground/40 mr-3 shrink-0" />
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} className={selectClass}>
        {children}
      </select>
    </div>
  );
}

export function FilterBar({ searchQuery, setSearchQuery, values, setValue, options, sort, setSort }: FilterBarProps) {
  const t = useT("category");
  const c = useT("common");
  const copyLabel = values.copy === "digital" ? c.digital : c.physical;
  const priceLabel = values.price === "with" ? t.withPrice : t.withoutPrice;
  const parts = [
    values.platform,
    values.copy && copyLabel,
    values.store,
    values.price && priceLabel,
    sort !== DEFAULT_SORT && t.sorts[sort],
  ].filter(Boolean) as string[];

  const search = (
      <div className="relative w-full group">
        <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-foreground/40 group-focus-within:text-primary transition-colors" />
        <input
          type="text"
          placeholder={t.searchPlaceholder}
          aria-label={t.searchLabel}
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="w-full pl-12 pr-4 py-3 rounded-2xl bg-foreground/5 border border-foreground/10 focus:ring-2 ring-primary outline-none transition-all"
        />
      </div>
  );

  return (
    <FilterPanel className="w-full mb-4" lead={search} activeCount={parts.length} summary={parts.join(" · ")}>
      <div className="flex flex-wrap gap-3 pt-1">
        {options.platforms.length > 1 && (
          <Select label={t.filterPlatform} icon={Filter} value={values.platform} onChange={(v) => setValue("platform", v)}>
            <option value="">{t.allPlatforms}</option>
            {options.platforms.map((p) => <option key={p} value={p}>{p}</option>)}
          </Select>
        )}
        {options.hasCopyChoice && (
          <Select label={t.filterCopy} icon={Filter} value={values.copy} onChange={(v) => setValue("copy", v)}>
            <option value="">{t.copyAny}</option>
            <option value="physical">{c.physical}</option>
            <option value="digital">{c.digital}</option>
          </Select>
        )}
        {options.stores.length > 1 && (
          <Select label={t.filterStore} icon={Filter} value={values.store} onChange={(v) => setValue("store", v)}>
            <option value="">{t.allStores}</option>
            {options.stores.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
        )}
        {options.hasPriceChoice && (
          <Select label={t.filterPrice} icon={Filter} value={values.price} onChange={(v) => setValue("price", v)}>
            <option value="">{t.anyPrice}</option>
            <option value="with">{t.withPrice}</option>
            <option value="without">{t.withoutPrice}</option>
          </Select>
        )}
        <Select label={t.sortBy} icon={ArrowUpDown} value={sort} onChange={(v) => setSort(v as SortKey)}>
          {SORTS.map((s) => <option key={s.key} value={s.key}>{t.sorts[s.key]}</option>)}
        </Select>
      </div>
    </FilterPanel>
  );
}
