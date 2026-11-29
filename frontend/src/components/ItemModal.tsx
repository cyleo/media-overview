"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import { MediaItemProps } from "./MediaCard";
import { Modal } from "./ui";
import { Trash2, Edit2, Check, RefreshCw, ImageIcon } from "lucide-react";
import { CoverSearch } from "./CoverSearch";
import { ItemEditForm, Form, toForm, toPayload } from "./ItemEditForm";
import { ItemDetails, ItemExtras } from "./ItemDetails";
import { fetchApi } from "@/lib/api";
import { useAction } from "@/lib/useAction";
import { ItemSource, MediaItem } from "@/types/media";
import { toCard } from "@/lib/media";
import { useT } from "@/lib/i18n";
import { useCurrency, useLocationNames, useSettingsStore } from "@/store/settingsStore";

interface ItemModalProps {
  item: MediaItemProps | null;
  isOpen: boolean;
  onClose: () => void;
  /** Called after a save or delete, so the page can refetch its list. */
  onChanged?: () => void;
}

export function ItemModal({ item, isOpen, onClose, onChanged }: ItemModalProps) {
  const t = useT("item");
  const c = useT("common");
  const currency = useCurrency();
  const locations = useSettingsStore((s) => s.locations);
  const locMap = useLocationNames();

  // The modal owns the full item: the card it was opened from goes stale after an edit.
  const [full, setFull] = useState<MediaItem | null>(null);
  const [sources, setSources] = useState<ItemSource[]>([]);
  const [form, setForm] = useState<Form | null>(null); // non-null while editing
  const saving = useAction((m) => alert(t.couldNotSave + m));
  const deleting = useAction((m) => alert(t.couldNotDelete + m));
  const [findCover, setFindCover] = useState(false);
  const patch = (change: Partial<Form>) => setForm((prev) => (prev ? { ...prev, ...change } : prev));
  // A cover pick can finish after the user opened another item: its answer must not overwrite that item.
  const shownId = useRef(item?.id);
  useEffect(() => {
    shownId.current = item?.id;
  });

  /* Reset when another item opens; the fetch below refills it. */
  /* eslint-disable react-hooks/set-state-in-effect */
  useEffect(() => {
    setFull(null);
    setSources([]);
    setForm(null);
    setFindCover(false);
    if (!isOpen || !item?.id) return;
    let stale = false; // closing A and opening B must not let A's late answer land on B
    fetchApi<MediaItem>(`/api/media/${item.id}`).then((data) => !stale && setFull(data)).catch(() => {});
    fetchApi<ItemSource[]>(`/api/media/${item.id}/sources`).then((rows) => !stale && setSources(rows)).catch(() => {});
    return () => {
      stale = true;
    };
  }, [isOpen, item?.id]);
  /* eslint-enable react-hooks/set-state-in-effect */

  if (!item) return null;
  const shown = full ? toCard(full, locMap) : item;
  const contents = full?.contents ?? [];

  const save = async (change: Partial<MediaItem>) => {
    const ok = await saving.run(async () => {
      setFull(await fetchApi<MediaItem>(`/api/media/${item.id}`, { method: "PUT", body: JSON.stringify(change) }));
      onChanged?.();
      return true;
    });
    return ok === true;
  };

  const handleDelete = async () => {
    if (!confirm(t.confirmDelete(shown.title))) return;
    await deleting.run(async () => {
      await fetchApi(`/api/media/${item.id}`, { method: "DELETE" });
      onClose();
      onChanged?.();
    });
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} label={shown.title} className="max-w-3xl flex flex-col">
      <div className="relative h-64 md:h-80 w-full shrink-0">
        {shown.imageUrl ? (
          <Image src={shown.imageUrl} alt="" fill sizes="(max-width: 1024px) 100vw, 800px" className="object-cover" priority />
        ) : (
          <div className="absolute inset-0 bg-gradient-to-br from-primary/30 to-foreground/10" />
        )}
        <div className="absolute inset-0 bg-gradient-to-t from-background via-background/20 to-transparent" />
        <div className="absolute bottom-0 left-0 right-0 p-6 md:p-8 flex flex-col gap-1 drop-shadow-md">
          <span className="text-sm font-semibold uppercase tracking-wider text-primary">{shown.platform}</span>
          {form ? (
            <input
              aria-label={t.title}
              value={form.title}
              onChange={(e) => patch({ title: e.target.value })}
              className="text-2xl md:text-4xl font-bold bg-background/80 border border-foreground/20 rounded-xl px-3 py-1.5 w-full text-foreground"
            />
          ) : (
            <h2 className="text-3xl md:text-5xl font-bold leading-tight text-foreground">{shown.title}</h2>
          )}
        </div>
      </div>

      <div className="p-6 md:p-8 flex-1 flex flex-col gap-8">
        {form ? (
          <ItemEditForm form={form} patch={patch} currency={currency} locations={locations} />
        ) : (
          <ItemDetails shown={shown} full={full} currency={currency} />
        )}

        <ItemExtras shown={shown} contents={contents} sources={sources} currency={currency} isSaving={saving.busy} save={save} />

        {findCover && !form && full?.id && (
          <CoverSearch
            item={{ ...full, id: full.id }}
            onClose={() => setFindCover(false)}
            onPicked={(updated) => {
              if (updated.id === shownId.current) {
                setFull(updated);
                setFindCover(false);
              }
              onChanged?.();
            }}
          />
        )}

        <div className="mt-auto pt-4 flex flex-wrap gap-3">
          {form ? (
            <>
              <button onClick={() => setForm(null)} className="px-6 py-3 rounded-xl bg-foreground/10 hover:bg-foreground/20 font-medium text-sm transition-colors">
                {c.cancel}
              </button>
              <button
                onClick={async () => (await save(toPayload(form))) && setForm(null)}
                disabled={saving.busy || !form.title.trim()}
                className="px-6 py-3 rounded-xl bg-primary text-white font-bold text-sm flex items-center gap-2 shadow-lg shadow-primary/20 ml-auto disabled:opacity-50"
              >
                {saving.busy ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
                {t.saveChanges}
              </button>
            </>
          ) : (
            <>
              {/* Editing starts from the stored item, not from the card: the card shows display fallbacks. */}
              <button
                onClick={() => {
                  if (!full) return;
                  setFindCover(false);
                  setForm(toForm(full));
                }}
                disabled={!full}
                className="px-4 sm:px-6 py-3 whitespace-nowrap flex items-center gap-2 rounded-xl bg-foreground/5 hover:bg-foreground/10 transition-colors font-medium text-sm disabled:opacity-50"
              >
                <Edit2 className="w-4 h-4" /> {t.editDetails}
              </button>
              <button
                onClick={() => setFindCover((open) => !open)}
                disabled={!full}
                className="px-4 sm:px-6 py-3 whitespace-nowrap flex items-center gap-2 rounded-xl bg-foreground/5 hover:bg-foreground/10 transition-colors font-medium text-sm disabled:opacity-50"
              >
                <ImageIcon className="w-4 h-4" /> {t.findCover}
              </button>
              <button
                onClick={handleDelete}
                className="px-4 sm:px-6 py-3 whitespace-nowrap flex items-center gap-2 rounded-xl bg-red-500/10 hover:bg-red-500/20 text-red-500 transition-colors font-medium text-sm ml-auto"
              >
                <Trash2 className="w-4 h-4" /> {t.removeItem}
              </button>
            </>
          )}
        </div>
      </div>
    </Modal>
  );
}
