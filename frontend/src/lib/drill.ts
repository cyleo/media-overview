import { isOtherKey } from "@/components/insights/chartTheme";

export type Copy = "" | "physical" | "digital";
export interface Filters {
  mediaType: string;
  platform: string;
  store: string;
  year: string;
  copy: Copy;
}
export const NO_FILTERS: Filters = { mediaType: "", platform: "", store: "", year: "", copy: "" };

export type SplitBy = "media_type" | "platform" | "store";

/** Merge a patch into the filters. A platform belongs to a category: changing the category drops it. */
export function applyPatch(f: Filters, patch: Partial<Filters>): Filters {
  return { ...f, ...(patch.mediaType !== undefined && patch.mediaType !== f.mediaType ? { platform: "" } : {}), ...patch };
}

/** Buckets ("Other", "Unknown") never drill; a media_type split only drills real categories (`categories` = their media types). */
export function canDrill(splitBy: SplitBy | undefined, key: string, categories: string[]): boolean {
  return !isOtherKey(key) && (splitBy !== "media_type" || categories.includes(key));
}

/** The filter patch for clicking `key` in a split; null when there is no split yet. */
export function drillPatch(splitBy: SplitBy | undefined, key: string): Partial<Filters> | null {
  if (!splitBy) return null;
  return splitBy === "media_type" ? { mediaType: key } : { [splitBy]: key };
}
