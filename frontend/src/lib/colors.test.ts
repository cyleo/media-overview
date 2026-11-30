import { describe, expect, it } from "vitest";
import { COLORS as C, categoryColor, platformColor } from "@/lib/colors";

describe("platformColor", () => {
  const cases: [string, string | null | undefined, string][] = [
    ["PS5", undefined, C.blue400],
    ["ps 5", undefined, C.blue400],
    ["PS4", undefined, C.blue500],
    ["PS Vita", undefined, C.blue300],
    ["Nintendo Switch 2", undefined, C.red400],
    ["Nintendo Switch", undefined, C.red500],
    ["Switch", undefined, C.red500],
    ["NSW", undefined, C.red500],
    ["4K UHD Blu-ray", undefined, C.amber400],
    ["Blu-ray 3D", undefined, C.sky600],
    ["Blu-ray", undefined, C.sky400],
    ["DVD", undefined, C.purple400],
    ["Vinyl", undefined, C.violet600],
    ["CD", undefined, C.violet400],
    ["Hardcover", undefined, C.amber700],
    ["Paperback", undefined, C.amber500],
    ["PC", undefined, C.slate400],
    ["Steam", undefined, C.slate400],
    // Unknown platform: category colour, else null.
    ["Mystery Box", "Games", C.pink500],
    ["Mystery Box", "Books", C.amber600],
    ["Mystery Box", undefined, null as unknown as string],
    [null as unknown as string, undefined, null as unknown as string],
    ["", "Music", C.violet500],
  ];
  it.each(cases)("%s (category %s)", (platform, category, expected) => {
    expect(platformColor(platform, category)).toBe(expected);
  });

  it("spelled-out PlayStation names get their generation's colour", () => {
    expect(platformColor("PlayStation 5")).toBe(C.blue400);
    expect(platformColor("PlayStation 4")).toBe(C.blue500);
    expect(platformColor("PlayStation Vita")).toBe(C.blue300);
    expect(platformColor("PlayStation Portable")).toBe(C.blue300);
    expect(platformColor("PlayStation")).toBe(C.blue500);
  });

  it("'Physical' does not match PlayStation and falls back to the category", () => {
    expect(platformColor("Physical", "Games")).toBe(C.pink500);
    expect(platformColor("Physical", "Collectibles")).toBe(C.yellow400);
    expect(platformColor("Physical")).toBeNull();
  });

  it("'Physical' on a film is the Blu-ray colour", () => {
    expect(platformColor("Physical", "Movies")).toBe(C.sky400);
    expect(platformColor(null, "Movies")).toBe(C.sky400);
  });

  it("Switch 2 never gets the Switch colour", () => {
    expect(platformColor("Nintendo Switch 2")).not.toBe(platformColor("Nintendo Switch"));
    expect(platformColor("Switch 2")).toBe(C.red400);
  });
});

describe("categoryColor", () => {
  it("knows the five categories and nothing else", () => {
    expect(categoryColor("Games")).toBe(C.pink500);
    expect(categoryColor("Movies")).toBe(C.sky500);
    expect(categoryColor("Books")).toBe(C.amber600);
    expect(categoryColor("Music")).toBe(C.violet500);
    expect(categoryColor("Collectibles")).toBe(C.yellow400);
    expect(categoryColor("Other")).toBeNull();
    expect(categoryColor(undefined)).toBeNull();
  });
});
