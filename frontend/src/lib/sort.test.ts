import { describe, expect, it } from "vitest";
import { SORTS, SortKey, isSortKey, sortItems } from "@/lib/sort";
import { MediaItem } from "@/types/media";

const item = (title: string, extra: Partial<MediaItem> = {}): MediaItem => ({ title, ...extra });
const titles = (rows: MediaItem[]) => rows.map((r) => r.title);
const sorted = (rows: MediaItem[], key: SortKey) => titles(sortItems(rows, key));

describe("sortItems", () => {
  it("has a case for every SortKey", () => {
    expect(SORTS.map((s) => s.key).sort()).toEqual(
      ["platform", "price-asc", "price-desc", "purchased", "rating", "recent", "title-asc", "title-desc", "year"],
    );
  });

  it("recent keeps API order and returns the same array", () => {
    const rows = [item("b"), item("a"), item("c")];
    expect(sortItems(rows, "recent")).toBe(rows);
    expect(titles(rows)).toEqual(["b", "a", "c"]);
  });

  it("does not mutate its input", () => {
    const rows = [item("b"), item("a"), item("c")];
    const out = sortItems(rows, "title-asc");
    expect(out).not.toBe(rows);
    expect(titles(rows)).toEqual(["b", "a", "c"]);
  });

  it("title: case-insensitive and numeric", () => {
    const rows = [item("Halo 10"), item("halo 2"), item("Zelda"), item("apex")];
    expect(sorted(rows, "title-asc")).toEqual(["apex", "halo 2", "Halo 10", "Zelda"]);
    expect(sorted(rows, "title-desc")).toEqual(["Zelda", "Halo 10", "halo 2", "apex"]);
  });

  it("platform: A-Z, missing last, ties by title", () => {
    const rows = [
      item("d", { platform: null }),
      item("c", { platform: "PS5" }),
      item("b", { platform: "" }),
      item("a", { platform: "PS5" }),
      item("e", { platform: "Nintendo Switch" }),
    ];
    expect(sorted(rows, "platform")).toEqual(["e", "a", "c", "b", "d"]);
  });

  // [key, field, values for A (low), B (mid), C (high)]
  const numeric: [SortKey, Partial<MediaItem>, Partial<MediaItem>, Partial<MediaItem>, string[]][] = [
    ["price-asc", { purchase_price: 5 }, { purchase_price: 20 }, { purchase_price: 60 }, ["A", "B", "C"]],
    ["price-desc", { purchase_price: 5 }, { purchase_price: 20 }, { purchase_price: 60 }, ["C", "B", "A"]],
    ["year", { year: 1998 }, { year: 2007 }, { year: 2021 }, ["C", "B", "A"]],
    ["purchased", { purchase_date: "2019-01-05" }, { purchase_date: "2021-06-30" }, { purchase_date: "2024-12-01" }, ["C", "B", "A"]],
    ["rating", { rating: 6 }, { rating: 7.5 }, { rating: 9 }, ["C", "B", "A"]],
  ];

  it.each(numeric)("%s orders values and puts missing ones last", (key, a, b, c, expected) => {
    const missing = [item("M1", {}), item("M2", { purchase_price: null, year: null, purchase_date: "", rating: null })];
    const rows = [missing[1], item("B", b), item("C", c), missing[0], item("A", a)];
    expect(sorted(rows, key)).toEqual([...expected, "M1", "M2"]);
  });

  it("price: 0 is a real value, not missing", () => {
    const rows = [item("none"), item("free", { purchase_price: 0 }), item("paid", { purchase_price: 10 })];
    expect(sorted(rows, "price-asc")).toEqual(["free", "paid", "none"]);
    expect(sorted(rows, "price-desc")).toEqual(["paid", "free", "none"]);
  });

  it("equal values fall back to title (case-insensitive, numeric)", () => {
    const rows = [item("Game 10", { year: 2000 }), item("game 2", { year: 2000 }), item("Alpha", { year: 2000 })];
    expect(sorted(rows, "year")).toEqual(["Alpha", "game 2", "Game 10"]);
    const priced = [item("b", { purchase_price: 5 }), item("a", { purchase_price: 5 })];
    expect(sorted(priced, "price-asc")).toEqual(["a", "b"]);
    expect(sorted(priced, "price-desc")).toEqual(["a", "b"]);
  });
});

describe("isSortKey", () => {
  it("accepts every key and rejects anything else", () => {
    for (const s of SORTS) expect(isSortKey(s.key)).toBe(true);
    for (const bad of ["", "Recent", "price", "nope", null, undefined, 3]) expect(isSortKey(bad)).toBe(false);
  });
});
