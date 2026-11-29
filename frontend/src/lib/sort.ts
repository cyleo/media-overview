import { MediaItem } from "@/types/media";

export type SortKey =
  | "recent" | "title-asc" | "title-desc" | "platform" | "price-desc" | "price-asc"
  | "year" | "purchased" | "rating";

export const DEFAULT_SORT: SortKey = "recent";

const collator = new Intl.Collator(undefined, { sensitivity: "base", numeric: true });
const byTitle = (a: MediaItem, b: MediaItem) => collator.compare(a.title ?? "", b.title ?? "");

/** Compare two optional values; missing values go last in both directions. */
function byValue<T extends number | string>(get: (i: MediaItem) => T | null | undefined, dir: 1 | -1) {
  return (a: MediaItem, b: MediaItem) => {
    const x = get(a), y = get(b);
    if (x == null || x === "") return y == null || y === "" ? byTitle(a, b) : 1;
    if (y == null || y === "") return -1;
    const d = x < y ? -1 : x > y ? 1 : 0;
    return d * dir || byTitle(a, b);
  };
}

export const SORTS: { key: SortKey; compare: ((a: MediaItem, b: MediaItem) => number) | null }[] = [
  { key: "recent", compare: null }, // API order; labels live in i18n/category.ts
  { key: "title-asc", compare: byTitle },
  { key: "title-desc", compare: (a, b) => byTitle(b, a) },
  {
    key: "platform",
    compare: (a, b) => {
      const p = a.platform ?? "", q = b.platform ?? "";
      if (!p || !q) return p === q ? byTitle(a, b) : p ? -1 : 1;
      return collator.compare(p, q) || byTitle(a, b);
    },
  },
  { key: "price-desc", compare: byValue((i) => i.purchase_price, -1) },
  { key: "price-asc", compare: byValue((i) => i.purchase_price, 1) },
  { key: "year", compare: byValue((i) => i.year, -1) },
  { key: "purchased", compare: byValue((i) => i.purchase_date, -1) },
  { key: "rating", compare: byValue((i) => i.rating, -1) },
];

export const isSortKey = (v: unknown): v is SortKey => SORTS.some((s) => s.key === v);

export function sortItems(rows: MediaItem[], key: SortKey): MediaItem[] {
  const compare = SORTS.find((s) => s.key === key)?.compare;
  return compare ? [...rows].sort(compare) : rows;
}
