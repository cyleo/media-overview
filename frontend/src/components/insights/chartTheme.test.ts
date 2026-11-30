import { describe, expect, it } from "vitest";
import { COLORS as C, OTHER_COLOR } from "@/lib/colors";
import { isOtherKey, seriesColors } from "@/components/insights/chartTheme";

describe("seriesColors", () => {
  it("media_type split uses the category colours", () => {
    const { color } = seriesColors("media_type", ["Games", "Movies", "Books"]);
    expect([color("Games"), color("Movies"), color("Books")]).toEqual([C.pink500, C.sky500, C.amber600]);
  });

  it("platform split uses platformColor with the category as fallback", () => {
    const { color } = seriesColors("platform", ["PS5", "Nintendo Switch 2", "Physical"], "Movies");
    expect(color("PS5")).toBe(C.blue400);
    expect(color("Nintendo Switch 2")).toBe(C.red400);
    expect(color("Physical")).toBe(C.sky400); // film on "Physical" = Blu-ray colour
  });

  it("a platform nothing knows is gray, not undefined", () => {
    expect(seriesColors("platform", ["Mystery"]).color("Mystery")).toBe(OTHER_COLOR);
  });

  it("keys that resolve to the same colour get distinct colours; the first keeps the original", () => {
    const { color } = seriesColors("platform", ["Blu-ray", "Physical", "Blu-ray 4"], "Movies");
    expect(color("Blu-ray")).toBe(C.sky400);
    expect(color("Physical")).not.toBe(C.sky400);
    expect(color("Physical")).toMatch(/^#[0-9a-f]{6}$/);
    // lightened towards white: every channel at least as high as the base
    const ch = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
    ch(color("Physical")).forEach((v, i) => expect(v).toBeGreaterThanOrEqual(ch(C.sky400)[i]));
    expect(new Set(["Blu-ray", "Physical", "Blu-ray 4"].map(color)).size).toBe(3);
  });

  it("Other buckets are gray and stack last", () => {
    const { color, stack } = seriesColors("platform", ["Other", "PS5", "Unknown", "Nintendo Switch"]);
    expect(color("Other")).toBe(OTHER_COLOR);
    expect(color("Unknown")).toBe(OTHER_COLOR);
    expect(color("Other stores")).toBe(OTHER_COLOR);
    expect(stack(["Other", "Unknown", "Nintendo Switch", "PS5"])).toEqual(["PS5", "Nintendo Switch", "Other", "Unknown"]);
  });

  it("a key missing from the ranking stacks after ranked keys but before the buckets", () => {
    const { stack } = seriesColors("platform", ["PS5", "Other"]);
    expect(stack(["Other", "Newcomer", "PS5"])).toEqual(["PS5", "Newcomer", "Other"]);
  });

  it("store split: distinct colours by rank, Other stores gray", () => {
    const ranked = ["Amazon", "Bol", "Steam", "Other stores"];
    const { color } = seriesColors("store", ranked);
    const first3 = ranked.slice(0, 3).map(color);
    expect(new Set(first3).size).toBe(3);
    expect(first3.every((c) => c !== OTHER_COLOR)).toBe(true);
    expect(color("Other stores")).toBe(OTHER_COLOR);
  });
});

describe("isOtherKey", () => {
  it("matches the three bucket names exactly", () => {
    for (const k of ["Other", "Other stores", "Unknown"]) expect(isOtherKey(k)).toBe(true);
    for (const k of ["other", "Others", "PS5", ""]) expect(isOtherKey(k)).toBe(false);
  });
});
