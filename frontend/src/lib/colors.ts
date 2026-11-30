/**
 * One colour per platform / category, used by the cover borders (MediaCard), the Insights charts and the
 * Top items list, so "PS5" is the same blue everywhere. Tailwind palette hex values, same in light and dark.
 * Families keep the hue the covers use; shades keep the members of one family apart when stacked.
 */
export const COLORS = {
  blue300: "#93c5fd", blue400: "#60a5fa", blue500: "#3b82f6", blue600: "#2563eb", blue700: "#1d4ed8", blue800: "#1e40af",
  red400: "#f87171", red500: "#ef4444", red700: "#b91c1c",
  emerald400: "#34d399", emerald500: "#10b981",
  slate400: "#94a3b8", lime500: "#84cc16",
  zinc300: "#d4d4d8", zinc400: "#a1a1aa", zinc600: "#52525b",
  amber400: "#fbbf24", amber500: "#f59e0b", amber600: "#d97706", amber700: "#b45309",
  sky400: "#38bdf8", sky500: "#0ea5e9", sky600: "#0284c7",
  purple400: "#c084fc", violet400: "#a78bfa", violet500: "#8b5cf6", violet600: "#7c3aed",
  yellow400: "#facc15", pink500: "#ec4899",
} as const;

/** The "Other" / "Other stores" / "Unknown" buckets. */
export const OTHER_COLOR = COLORS.zinc600;

const C = COLORS;

/** Category colour for the media_type splits; the Books/Music/Collectibles ones double as cover fallbacks. */
export function categoryColor(mediaType: string | null | undefined): string | null {
  switch (mediaType) {
    case "Games": return C.pink500;
    case "Movies": return C.sky500;
    case "Books": return C.amber600;
    case "Music": return C.violet500;
    case "Collectibles": return C.yellow400;
    default: return null;
  }
}

/** Platform / format colour; falls back to the category, null when nothing fits. */
export function platformColor(platform: string | null | undefined, category?: string | null): string | null {
  // "PlayStation 5" -> "ps5", so the spelled-out names get their generation's colour too.
  const p = (platform ?? "").toLowerCase().trim().replace(/^playstation\s?/, "ps");
  if (p) {
    // PlayStation: "ps…" at the start only, so "Physical" never matches.
    if (/^ps\s?vita|^psp|vita/.test(p)) return C.blue300;
    if (/^ps\s?5/.test(p)) return C.blue400;
    if (/^ps\s?4/.test(p)) return C.blue500;
    if (/^ps\s?3/.test(p)) return C.blue600;
    if (/^ps\s?2/.test(p)) return C.blue700;
    if (/^ps\s?(1|x)\b|^psone/.test(p)) return C.blue800;
    if (/^ps\b|playstation/.test(p)) return C.blue500;
    // Nintendo: check "switch 2" before "switch".
    if (/switch\s?2/.test(p)) return C.red400;
    if (/switch|nsw|^nintendo$/.test(p)) return C.red500;
    if (/wii|3ds|\bn?ds\b|dsi|gamecube|n64|game\s?boy|gba/.test(p)) return C.red700;
    if (/xbox\s?series|xsx/.test(p)) return C.emerald400;
    if (/xbox/.test(p)) return C.emerald500;
    if (p === "pc" || /steam|windows/.test(p)) return C.slate400;
    if (/android/.test(p)) return C.lime500;
    if (/ios|iphone|ipad/.test(p)) return C.zinc300;
    if (/4k|uhd/.test(p)) return C.amber400;
    if (/blu-?ray\s?3d/.test(p)) return C.sky600;
    if (/blu-?ray/.test(p)) return C.sky400;
    if (/dvd/.test(p)) return C.purple400;
    if (/vinyl/.test(p)) return C.violet600;
    if (/\bcd\b/.test(p)) return C.violet400;
    if (/hardcover/.test(p)) return C.amber700;
    if (/paperback/.test(p)) return C.amber500;
    if (p === "digital") return C.zinc400;
  }
  // A film on "Physical" is almost always a Blu-ray.
  return category === "Movies" ? C.sky400 : categoryColor(category);
}
