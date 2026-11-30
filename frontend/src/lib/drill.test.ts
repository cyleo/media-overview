import { describe, expect, it } from "vitest";
import { Filters, NO_FILTERS, applyPatch, canDrill, drillPatch } from "@/lib/drill";

const CATS = ["Games", "Movies", "Books", "Music", "Collectibles"];

describe("applyPatch", () => {
  it("drilling Games -> Nintendo Switch 2 -> a store builds up the filters", () => {
    let f = NO_FILTERS;
    f = applyPatch(f, drillPatch("media_type", "Games")!);
    expect(f).toEqual({ ...NO_FILTERS, mediaType: "Games" });
    f = applyPatch(f, drillPatch("platform", "Nintendo Switch 2")!);
    expect(f).toEqual({ ...NO_FILTERS, mediaType: "Games", platform: "Nintendo Switch 2" });
    f = applyPatch(f, drillPatch("store", "Amazon")!);
    expect(f).toEqual({ mediaType: "Games", platform: "Nintendo Switch 2", store: "Amazon", year: "", copy: "" });
  });

  const full: Filters = { mediaType: "Games", platform: "PS5", store: "Bol", year: "2024", copy: "physical" };

  it("changing category drops the platform but keeps store, year and copy", () => {
    expect(applyPatch(full, { mediaType: "Movies" })).toEqual({ ...full, mediaType: "Movies", platform: "" });
    expect(applyPatch(full, { mediaType: "" })).toEqual({ ...full, mediaType: "", platform: "" });
  });

  it("keeping the same category keeps the platform", () => {
    expect(applyPatch(full, { mediaType: "Games" })).toEqual(full);
  });

  it("other patches leave the platform alone", () => {
    expect(applyPatch(full, { year: "2020" })).toEqual({ ...full, year: "2020" });
  });

  it("a patch that sets mediaType and platform together keeps the new platform", () => {
    expect(applyPatch(full, { mediaType: "Movies", platform: "DVD" })).toEqual({ ...full, mediaType: "Movies", platform: "DVD" });
  });

  it("does not mutate the previous filters", () => {
    const before = { ...full };
    applyPatch(full, { mediaType: "Books" });
    expect(full).toEqual(before);
  });
});

describe("canDrill", () => {
  it("buckets are not drillable", () => {
    for (const by of ["media_type", "platform", "store"] as const)
      for (const k of ["Other", "Other stores", "Unknown"]) expect(canDrill(by, k, CATS)).toBe(false);
  });

  it("media_type split: only real categories", () => {
    expect(canDrill("media_type", "Games", CATS)).toBe(true);
    expect(canDrill("media_type", "Misc", CATS)).toBe(false);
  });

  it("platform and store splits: any real key", () => {
    expect(canDrill("platform", "PS5", CATS)).toBe(true);
    expect(canDrill("store", "Amazon", CATS)).toBe(true);
  });
});

describe("drillPatch", () => {
  it("maps the split to its filter", () => {
    expect(drillPatch("media_type", "Games")).toEqual({ mediaType: "Games" });
    expect(drillPatch("platform", "PS5")).toEqual({ platform: "PS5" });
    expect(drillPatch("store", "Bol")).toEqual({ store: "Bol" });
  });

  it("is null without a split", () => {
    expect(drillPatch(undefined, "x")).toBeNull();
  });
});
