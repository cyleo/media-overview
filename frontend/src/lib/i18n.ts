import { useSyncExternalStore } from "react";
import { messages } from "@/i18n";

/**
 * UI language (English or Dutch), per browser. No library: every screen has its own message file in
 * src/i18n/ with an `en` and an `nl` object of the same shape (TypeScript enforces it), read with useT.
 */
export type Lang = "en" | "nl";
export const LANGS: Lang[] = ["en", "nl"];
const KEY = "media-overview:lang";
const listeners = new Set<() => void>();

function read(): Lang {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "en" || saved === "nl") return saved;
  } catch {}
  return typeof navigator !== "undefined" && navigator.language?.toLowerCase().startsWith("nl") ? "nl" : "en";
}

export function setLang(lang: Lang) {
  try {
    localStorage.setItem(KEY, lang);
  } catch {}
  listeners.forEach((l) => l());
}

const subscribe = (cb: () => void) => {
  listeners.add(cb);
  return () => void listeners.delete(cb);
};

/** The current language; "en" while rendering on the server, the saved or browser language after hydration. */
export const useLang = (): Lang => useSyncExternalStore(subscribe, read, () => "en");

/** Locale for toLocaleString / toLocaleDateString, so "1.234,56" follows the chosen language. */
export const localeOf = (lang: Lang) => (lang === "nl" ? "nl-NL" : "en-GB");
export const useLocale = () => localeOf(useLang());

/** Messages of one area in the current language: `const t = useT("insights"); t.title`. */
export function useT<A extends keyof typeof messages>(area: A): (typeof messages)[A]["en"] {
  return messages[area][useLang()];
}

/** "€1,234.56" (en) or "€1.234,56" (nl): every amount in the app goes through this. */
export const formatMoney = (currency: string, locale: string, v: number) =>
  `${currency}${v.toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
