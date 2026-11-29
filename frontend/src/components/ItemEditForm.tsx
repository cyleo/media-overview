import type { InputHTMLAttributes } from "react";
import { Field, inputClass } from "./ui";
import { MEDIA_TYPES, COMPLETENESS } from "@/lib/media";
import { useT } from "@/lib/i18n";
import { MediaItem, Location } from "@/types/media";

// The edit form holds strings (what inputs produce); toPayload turns them back into API values.
export const FORM_KEYS = ["title", "platform", "media_type", "year", "purchase_price", "current_value", "purchase_date", "store", "location_id", "edition", "completeness", "creator", "account"] as const;
export type Form = Record<(typeof FORM_KEYS)[number], string>;

export const toForm = (item: MediaItem): Form => {
  const raw = item as unknown as Record<string, unknown>;
  const form = Object.fromEntries(FORM_KEYS.map((k) => [k, raw[k] == null ? "" : String(raw[k])])) as Form;
  return { ...form, purchase_date: form.purchase_date.slice(0, 10) };
};

export const toPayload = (form: Form): Partial<MediaItem> => {
  const text = (v: string) => v.trim() || null;
  const number = (v: string) => (v.trim() ? Number(v) : null);
  return {
    title: form.title.trim(),
    platform: text(form.platform),
    media_type: form.media_type || null,
    year: number(form.year),
    purchase_price: number(form.purchase_price),
    current_value: number(form.current_value),
    purchase_date: form.purchase_date || null,
    store: text(form.store),
    location_id: form.location_id || null,
    edition: text(form.edition),
    completeness: (form.completeness || null) as MediaItem["completeness"],
    creator: text(form.creator),
    account: form.completeness === "digital" ? text(form.account) : null,
  };
};

/** The edit grid. `form` holds strings; `patch` merges a change into it. */
export function ItemEditForm({ form, patch, currency, locations }: { form: Form; patch: (change: Partial<Form>) => void; currency: string; locations: Location[] }) {
  const t = useT("item");
  const c = useT("common");
  const input = (key: keyof Form, label: string, props: InputHTMLAttributes<HTMLInputElement> = {}) => (
    <Field label={label}>
      <input className={inputClass} value={form?.[key] ?? ""} onChange={(e) => patch({ [key]: e.target.value })} {...props} />
    </Field>
  );
  const select = (key: keyof Form, label: string, options: [string, string][]) => (
    <Field label={label}>
      <select className={inputClass} value={form?.[key] ?? ""} onChange={(e) => patch({ [key]: e.target.value })}>
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </Field>
  );
  const creatorLabel = form?.media_type === "Music" ? t.artist : t.author;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 bg-foreground/5 p-6 rounded-2xl border border-foreground/10">
      {input("platform", t.platformFormat)}
      {select("media_type", t.category, MEDIA_TYPES.map((m) => [m, c.mediaTypes[m] ?? m]))}
      {input("year", t.year, { type: "number", inputMode: "numeric" })}
      {(form.media_type === "Books" || form.media_type === "Music" || !!form.creator) &&
        input("creator", creatorLabel, { placeholder: form.media_type === "Music" ? t.creatorMusicPlaceholder : t.creatorPlaceholder })}
      {input("purchase_price", t.purchasePrice(currency), { type: "number", step: "0.01", inputMode: "decimal" })}
      {input("current_value", t.valueNowCurrency(currency), { type: "number", step: "0.01", inputMode: "decimal" })}
      {input("purchase_date", t.purchaseDate, { type: "date" })}
      {input("store", t.store, { placeholder: t.storePlaceholder })}
      {input("edition", t.edition, { placeholder: t.editionPlaceholder })}
      {select("completeness", t.condition, [["", t.unknown], ...Object.keys(COMPLETENESS).map((k): [string, string] => [k, c.completeness[k] ?? COMPLETENESS[k]])])}
      {form.completeness === "digital"
        ? input("account", t.account, { placeholder: t.accountPlaceholder })
        : select("location_id", t.location, [["", t.none], ...locations.map((l): [string, string] => [l.id, l.name])])}
    </div>
  );
}
