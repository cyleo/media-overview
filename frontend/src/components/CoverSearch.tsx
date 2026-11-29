"use client";

import { useState, type FormEvent } from "react";
import { Search, Upload, RefreshCw, X } from "lucide-react";
import { fetchApi } from "@/lib/api";
import { useAction } from "@/lib/useAction";
import { CoverCandidate, MediaItem } from "@/types/media";
import { inputClass } from "./ui";
import { useT } from "@/lib/i18n";

interface CoverSearchProps {
  item: MediaItem & { id: string };
  /** Called with the updated item after a cover was picked or uploaded. */
  onPicked: (item: MediaItem) => void;
  onClose: () => void;
}

/** Manual cover search for titles the automatic lookup missed: search, pick a cover, or upload an own image. */
export function CoverSearch({ item, onPicked, onClose }: CoverSearchProps) {
  const t = useT("item");
  const [query, setQuery] = useState(item.title);
  const [results, setResults] = useState<CoverCandidate[] | null>(null);
  const [useTitle, setUseTitle] = useState(false);
  const [broken, setBroken] = useState<Set<string>>(new Set());

  const { busy, error, run } = useAction();

  const search = (e: FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    run(async () => {
      setResults(null);
      setBroken(new Set());
      setResults(await fetchApi<CoverCandidate[]>(`/api/media/${item.id}/cover-search?q=${encodeURIComponent(query.trim())}`));
    });
  };

  const pick = (c: CoverCandidate) =>
    run(async () => onPicked(await fetchApi<MediaItem>(`/api/media/${item.id}/cover`, { method: "POST", body: JSON.stringify({ ...c, use_title: useTitle }) })));

  const upload = (file: File | undefined) => {
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    run(async () => onPicked(await fetchApi<MediaItem>(`/api/media/${item.id}/cover/upload`, { method: "POST", body })));
  };

  // Cover Art Archive lists albums without a front image; hide what does not load.
  const shown = (results ?? []).filter((c) => !broken.has(c.image_url));

  return (
    <div className="flex flex-col gap-4 rounded-2xl bg-foreground/5 border border-foreground/10 p-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold">{t.findACover}</h3>
        <button onClick={onClose} aria-label={t.closeCoverSearch} className="p-1 rounded-lg hover:bg-foreground/10">
          <X className="w-4 h-4" />
        </button>
      </div>
      <form onSubmit={search} className="flex gap-2">
        <input className={inputClass} value={query} onChange={(e) => setQuery(e.target.value)} aria-label={t.searchTitle} placeholder={t.titleToSearch} />
        <button type="submit" disabled={busy || !query.trim()} className="px-4 rounded-xl bg-primary text-white font-semibold text-sm flex items-center gap-2 disabled:opacity-50">
          {busy ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />} {t.search}
        </button>
      </form>
      <label className="flex items-center gap-2 text-xs text-foreground/70 cursor-pointer">
        <input type="checkbox" checked={useTitle} onChange={(e) => setUseTitle(e.target.checked)} className="w-4 h-4 accent-primary" />
        {t.useCoverName}
      </label>
      {error && <p role="alert" className="text-sm text-red-500 whitespace-pre-line">{error}</p>}
      {results && shown.length === 0 && !busy && <p className="text-sm text-foreground/60">{t.nothingFound}</p>}
      {shown.length > 0 && (
        <ul className="grid grid-cols-3 sm:grid-cols-4 gap-3">
          {shown.map((c) => (
            <li key={c.image_url}>
              <button onClick={() => pick(c)} disabled={busy} className="w-full text-left rounded-xl overflow-hidden border border-foreground/10 hover:border-primary disabled:opacity-50">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={c.image_url}
                  alt=""
                  loading="lazy"
                  onError={() => setBroken((prev) => new Set(prev).add(c.image_url))}
                  className="w-full aspect-[3/4] object-cover bg-foreground/10"
                />
                <span className="block px-2 pt-1 text-xs font-semibold line-clamp-2">{c.title}</span>
                <span className="block px-2 pb-1.5 text-[10px] text-foreground/50">
                  {[c.year, c.creator, c.source].filter(Boolean).join(" · ")}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <label className="inline-flex items-center gap-2 self-start px-3 py-2 rounded-xl bg-foreground/10 hover:bg-foreground/20 text-xs font-medium cursor-pointer focus-within:ring-2 focus-within:ring-foreground/40">
        <Upload className="w-4 h-4" /> {t.uploadOwn}
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="sr-only"
          disabled={busy}
          onChange={(e) => {
            upload(e.target.files?.[0]);
            e.target.value = ""; // so the same file can be chosen again after an error
          }}
        />
      </label>
    </div>
  );
}
