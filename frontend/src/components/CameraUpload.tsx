"use client";

import { useState, useEffect } from "react";
import { Camera, Upload, Loader2, Image as ImageIcon, MapPin, Banknote, Store, AlertTriangle, Plus, Copy, Check, Sparkles } from "lucide-react";
import { Field, Modal, inputClass } from "./ui";
import { fetchApi, errorMessage } from "@/lib/api";
import { MediaItem } from "@/types/media";
import { MEDIA_TYPES } from "@/lib/media";
import { formatMoney, useLocale, useT } from "@/lib/i18n";
import { useCurrency, useSettingsStore } from "@/store/settingsStore";

interface CameraUploadProps {
  isOpen: boolean;
  onClose: () => void;
}

// UI-only flag: items you already own start unchecked, so "Save" just adds the new ones.
type ReviewItem = MediaItem & { selected: boolean };
const toReview = (data: MediaItem & { items?: MediaItem[] }): ReviewItem[] =>
  (data.items?.length ? data.items : [data]).map((i) => ({ ...i, selected: !i.already_in_collection }));

export function CameraUpload({ isOpen, onClose }: CameraUploadProps) {
  const t = useT("snap");
  const c = useT("common");
  const currency = useCurrency();
  const locale = useLocale();
  const locations = useSettingsStore((s) => s.locations);
  const bumpCollection = useSettingsStore((s) => s.bumpCollection);
  const [error, setError] = useState<string | null>(null);
  const [isScanning, setIsScanning] = useState(false);
  const [reviewResult, setReviewResult] = useState<ReviewItem[] | null>(null);
  const [saveImageLocally, setSaveImageLocally] = useState<boolean>(true);
  // Digital library screenshot: every found game becomes a digital copy on this store account.
  const [digital, setDigital] = useState(false);
  const [account, setAccount] = useState(() => {
    try {
      return localStorage.getItem("snap.account") ?? "";
    } catch {
      return "";
    }
  });
  const rememberAccount = (v: string) => {
    setAccount(v);
    try {
      localStorage.setItem("snap.account", v);
    } catch {}
  };
  const [isSaving, setIsSaving] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [prompt, setPrompt] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [pasted, setPasted] = useState("");

  // Own-AI flow: copy the Snap prompt into the Gemini/Claude app with a photo, paste the answer back.
  const loadPrompt = () => {
    if (prompt === null) {
      fetchApi<{ prompt: string }>("/api/media/snap/prompt")
        .then((r) => setPrompt(r.prompt))
        .catch((err) => setError(errorMessage(err)));
    }
  };

  const copyPrompt = async () => {
    if (!prompt) return;
    try {
      await navigator.clipboard.writeText(prompt);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError(t.copyBlocked);
    }
  };

  const importPasted = async () => {
    setError(null);
    try {
      const data = await fetchApi<MediaItem & { items?: MediaItem[] }>("/api/media/snap/preview", {
        method: "POST",
        body: JSON.stringify({ text: pasted, digital, account }),
      });
      setReviewResult(toReview(data));
      setPasted("");
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  // Seconds counter while the AI reads the photo; a full shelf takes up to ~30 s.
  useEffect(() => {
    if (!isScanning) return;
    setElapsed(0);
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [isScanning]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // picking the same photo again must fire a change
    if (file) uploadFile(file);
  };

  const uploadFile = async (file: File) => {
    setIsScanning(true);
    setError(null);
    setReviewResult(null);

    const formData = new FormData();
    formData.append("file", file);
    formData.append("save_image", saveImageLocally && !digital ? "true" : "false");
    formData.append("digital", digital ? "true" : "false");
    formData.append("account", account);

    try {
      setReviewResult(toReview(await fetchApi("/api/media/snap", { method: "POST", body: formData })));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setIsScanning(false);
    }
  };

  const selectedCount = reviewResult?.filter((r) => r.selected).length ?? 0;
  const patch = (idx: number, change: Partial<ReviewItem>) =>
    setReviewResult((prev) => (prev ? prev.map((item, i) => (i === idx ? { ...item, ...change } : item)) : null));

  const handleConfirm = async () => {
    const toSave = reviewResult?.filter((r) => r.selected) ?? [];
    if (toSave.length === 0) return;
    setIsSaving(true);
    setError(null);

    // One at a time: a shelf can be 20+ items, and a burst of parallel saves overloads the backend.
    const failed: ReviewItem[] = [];
    let reason = "";
    for (const res of toSave) {
      const {
        selected: _selected,
        id: _id,
        already_in_collection: _already,
        existing_item: _existing,
        item_id: _itemId,
        merged: _merged,
        match_reason: _reason,
        ...saveData
      } = res;
      try {
        await fetchApi("/api/media/", {
          method: "POST",
          // A checked item you already own means a second copy, not a merge into the first.
          body: JSON.stringify({ ...saveData, source: saveData.source || "snap", force: !!res.already_in_collection }),
        });
      } catch (err) {
        failed.push(res);
        reason = errorMessage(err);
      }
    }
    setIsSaving(false);

    if (failed.length < toSave.length) bumpCollection();
    if (failed.length > 0) {
      // Saved items leave the list; only the failed ones stay for a retry.
      setReviewResult(failed);
      setError(t.partlyFailed(toSave.length - failed.length, failed.length, reason));
      return;
    }
    onClose();
    setReviewResult(null);
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} label={t.modalLabel} className="max-w-xl p-6 sm:p-8 text-center flex flex-col items-center">
            <div className="w-16 h-16 rounded-full bg-primary/10 flex items-center justify-center mb-6 text-primary">
              <Camera className="w-8 h-8" />
            </div>

            {reviewResult && reviewResult.length > 0 ? (
              <div className="w-full flex flex-col gap-6 items-start text-left">
                <div className="w-full sticky top-0 bg-background/95 backdrop-blur-md pb-2 z-10">
                  <h2 className="text-2xl font-bold mb-1">
                    {reviewResult.length > 1 ? t.itemsFound(reviewResult.length) : t.confirmDetails}
                  </h2>
                  <p className="text-foreground/60 text-sm">
                    {reviewResult.some((r) => r.already_in_collection)
                      ? t.uncheckOwned
                      : t.uncheckUnwanted}
                  </p>
                  {reviewResult[0]?.completeness === "digital" && (
                    <p className="text-xs font-semibold text-primary mt-1">
                      {t.digitalCopies}{reviewResult[0].account ? t.onAccount(reviewResult[0].account) : t.noAccountSet}
                    </p>
                  )}
                </div>

                {error && (
                  <div className="w-full p-3 bg-red-500/10 text-red-500 rounded-xl text-sm border border-red-500/20">
                    {error}
                  </div>
                )}

                <div className="w-full flex flex-col gap-4">
                  {reviewResult.map((res, idx) => {
                    const toggle = (
                      <input
                        type="checkbox"
                        checked={res.selected}
                        onChange={(e) => patch(idx, { selected: e.target.checked })}
                        aria-label={t.addItem(res.title)}
                        className="w-5 h-5 flex-shrink-0 accent-primary cursor-pointer"
                      />
                    );
                    if (!res.selected) {
                      return (
                        <label
                          key={idx}
                          className="w-full flex items-center gap-3 p-3 rounded-2xl border border-foreground/10 bg-foreground/5 cursor-pointer opacity-70"
                        >
                          {toggle}
                          <span className="flex-1 min-w-0 truncate font-semibold text-sm">{res.title}</span>
                          {res.already_in_collection ? (
                            <span className="text-[10px] font-bold uppercase tracking-wider text-amber-500 flex-shrink-0">{t.alreadyOwned}</span>
                          ) : (
                            res.platform && <span className="text-xs text-foreground/50 flex-shrink-0">{res.platform}</span>
                          )}
                        </label>
                      );
                    }
                    return (
                    <div
                      key={idx}
                      className="w-full relative glass-panel p-5 rounded-2xl border border-foreground/10 bg-foreground/5 grid gap-4"
                    >
                      {/* padded label: a 20px checkbox alone is too small a tap target */}
                      <label className="absolute top-0 right-0 p-3 cursor-pointer">{toggle}</label>

                      {res.already_in_collection && res.existing_item && (
                        <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-left flex flex-col gap-1.5 pr-8">
                          <div className="flex items-center gap-2 text-amber-500 font-bold text-sm">
                            <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                            <span>{t.alreadyInCollection}</span>
                            {res.match_reason && (
                              <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full bg-amber-500/20">
                                {res.match_reason}
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-foreground/80">
                            <span className="font-semibold">{res.existing_item.title}</span>
                            {res.existing_item.platform ? ` • ${res.existing_item.platform}` : ""}
                            {res.existing_item.media_type ? ` (${c.mediaTypes[res.existing_item.media_type] ?? res.existing_item.media_type})` : ""}
                            {res.existing_item.year ? ` • ${res.existing_item.year}` : ""}
                            {res.existing_item.purchase_price != null ? ` • ${formatMoney(currency, locale, res.existing_item.purchase_price)}` : ""}
                            {res.existing_item.store ? ` • ${res.existing_item.store}` : ""}
                          </div>
                        </div>
                      )}

                      <Field label={t.title} className="pr-8">
                        <input className={`${inputClass} font-bold text-lg`} value={res.title || ""} onChange={(e) => patch(idx, { title: e.target.value })} />
                      </Field>

                      {(res.media_type === "Books" || res.media_type === "Music" || !!res.creator) && (
                        <Field label={res.media_type === "Music" ? t.artist : t.author}>
                          <input className={inputClass} value={res.creator || ""} onChange={(e) => patch(idx, { creator: e.target.value })} />
                        </Field>
                      )}

                      <div className="grid grid-cols-2 gap-4">
                        <Field label={t.platform}>
                          <input className={inputClass} value={res.platform || ""} onChange={(e) => patch(idx, { platform: e.target.value })} placeholder={t.platformPlaceholder} />
                        </Field>
                        <Field label={t.category}>
                          <select className={inputClass} value={res.media_type || "Games"} onChange={(e) => patch(idx, { media_type: e.target.value })}>
                            {MEDIA_TYPES.map((m) => <option key={m} value={m}>{c.mediaTypes[m] ?? m}</option>)}
                          </select>
                        </Field>
                        <Field label={t.year}>
                          <input
                            type="number"
                            inputMode="numeric"
                            className={inputClass}
                            value={res.year ?? ""}
                            onChange={(e) => patch(idx, { year: e.target.value ? parseInt(e.target.value, 10) : null })}
                          />
                        </Field>
                        {res.completeness !== "digital" && (
                          <Field label={<><MapPin className="w-3 h-3 text-primary" /> {t.location}</>}>
                            <select className={inputClass} value={res.location_id || ""} onChange={(e) => patch(idx, { location_id: e.target.value || null })}>
                              <option value="">{t.none}</option>
                              {locations.map((loc) => <option key={loc.id} value={loc.id}>{loc.name}</option>)}
                            </select>
                          </Field>
                        )}
                        <Field label={<><Banknote className="w-3 h-3 text-green-500" /> {t.price(currency)}</>}>
                          <input
                            type="number"
                            step="0.01"
                            inputMode="decimal"
                            className={inputClass}
                            value={res.purchase_price ?? ""}
                            onChange={(e) => patch(idx, { purchase_price: e.target.value ? parseFloat(e.target.value) : null })}
                          />
                        </Field>
                        <Field label={<><Store className="w-3 h-3 text-primary" /> {t.store}</>}>
                          <input className={inputClass} value={res.store || ""} onChange={(e) => patch(idx, { store: e.target.value })} placeholder={t.storePlaceholder} />
                        </Field>
                      </div>
                    </div>
                    );
                  })}
                </div>

                <div className="flex flex-wrap gap-3 w-full pt-4 sticky bottom-0 bg-background/95 backdrop-blur-md mt-auto">
                  <button
                    onClick={() => (setReviewResult(null), setError(null))}
                    className="flex-1 py-4 bg-foreground/5 text-foreground rounded-2xl font-bold hover:bg-foreground/10 transition-colors border border-foreground/10"
                  >
                    {t.retake}
                  </button>
                  <button
                    onClick={handleConfirm}
                    disabled={selectedCount === 0 || isSaving}
                    className="flex-[2] py-4 bg-primary text-white rounded-2xl font-bold hover:scale-[1.02] shadow-lg shadow-primary/20 transition-all disabled:opacity-50 flex items-center justify-center gap-2"
                  >
                    {isSaving ? t.saving : selectedCount === 0 ? t.nothingSelected : <><Plus className="w-4 h-4" /> {t.saveItems(selectedCount)}</>}
                  </button>
                </div>
              </div>
            ) : (
              <>
                <h2 className="text-2xl font-bold mb-2">{t.heading}</h2>
                <p className="text-foreground/60 mb-4">
                  {t.intro}
                </p>

                {error && (
                  <div className="p-3 bg-red-500/10 text-red-500 rounded-xl text-sm mb-4 border border-red-500/20 w-full text-left">
                    {error}
                  </div>
                )}

                {isScanning ? (
                  <div className="flex flex-col items-center gap-4 py-8">
                    <Loader2 className="w-8 h-8 animate-spin text-primary" />
                    <p className="font-medium animate-pulse">{t.analyzing(elapsed)}</p>
                    <p className="text-xs text-foreground/50 max-w-xs">
                      {elapsed < 45
                        ? t.analyzingWait
                        : t.analyzingLong}
                    </p>
                  </div>
                ) : (
                  <div className="flex flex-col gap-4 w-full">
                    {/* Digital library: a screenshot of your PS5/Switch library or store purchases */}
                    <div className="rounded-2xl bg-foreground/5 border border-foreground/10 text-xs font-semibold">
                      <label className="flex items-center justify-between p-3 cursor-pointer">
                        <span className="text-foreground/80 text-left">{t.digitalGames}</span>
                        <input
                          type="checkbox"
                          checked={digital}
                          onChange={(e) => setDigital(e.target.checked)}
                          className="w-4 h-4 rounded accent-primary"
                        />
                      </label>
                      {digital && (
                        <input
                          value={account}
                          onChange={(e) => rememberAccount(e.target.value)}
                          aria-label={t.storeAccount}
                          placeholder={t.accountPlaceholder}
                          className="mx-3 mb-3 w-[calc(100%-1.5rem)] bg-background/50 border border-foreground/10 rounded-lg px-3 py-2 font-medium focus:outline-none focus:ring-2 ring-primary/50"
                        />
                      )}
                    </div>

                    {/* Optional Image Save Toggle */}
                    <label className="flex items-center justify-between p-3 rounded-2xl bg-foreground/5 border border-foreground/10 text-xs font-semibold cursor-pointer">
                      <span className="flex items-center gap-2 text-foreground/80">
                        <ImageIcon className="w-4 h-4 text-primary" /> {t.saveSnapLocally}
                      </span>
                      <input
                        type="checkbox"
                        checked={saveImageLocally}
                        onChange={(e) => setSaveImageLocally(e.target.checked)}
                        className="w-4 h-4 rounded text-primary focus:ring-primary accent-primary"
                      />
                    </label>

                    <div className="flex gap-4 w-full">
                      <label className="flex-1 cursor-pointer">
                        <input
                          type="file"
                          capture="environment"
                          accept="image/*"
                          className="hidden"
                          onChange={handleFileChange}
                        />
                        <div className="w-full py-4 bg-primary text-white rounded-2xl font-bold hover:scale-105 transition-transform flex items-center justify-center gap-2">
                          <Camera className="w-5 h-5" /> {t.camera}
                        </div>
                      </label>
                      <label className="flex-1 cursor-pointer">
                        <input
                          type="file"
                          accept="image/*"
                          className="hidden"
                          onChange={handleFileChange}
                        />
                        <div className="w-full py-4 bg-foreground/5 text-foreground rounded-2xl font-bold hover:bg-foreground/10 transition-colors flex items-center justify-center gap-2 border border-foreground/10">
                          <Upload className="w-5 h-5" /> {t.uploadFile}
                        </div>
                      </label>
                    </div>

                    <details
                      className="w-full text-left rounded-2xl bg-foreground/5 border border-foreground/10"
                      onToggle={(e) => (e.currentTarget as HTMLDetailsElement).open && loadPrompt()}
                    >
                      <summary className="cursor-pointer p-3 text-xs font-semibold flex items-center gap-2 text-foreground/80">
                        <Sparkles className="w-4 h-4 text-primary" /> {t.ownAi}
                      </summary>
                      <div className="px-3 pb-3 flex flex-col gap-3 text-xs">
                        <p className="text-foreground/60">
                          {t.ownAiSteps}
                        </p>
                        <textarea
                          readOnly
                          value={prompt ?? c.loading}
                          rows={4}
                          className="w-full bg-background/50 border border-foreground/10 rounded-lg p-2 font-mono text-[11px] text-foreground/70"
                          onFocus={(e) => e.currentTarget.select()}
                        />
                        <button
                          onClick={copyPrompt}
                          disabled={!prompt}
                          className="py-2.5 rounded-xl bg-primary text-white font-bold flex items-center justify-center gap-2 disabled:opacity-50"
                        >
                          {copied ? <><Check className="w-4 h-4" /> {t.copied}</> : <><Copy className="w-4 h-4" /> {t.copyPrompt}</>}
                        </button>
                        <textarea
                          value={pasted}
                          onChange={(e) => setPasted(e.target.value)}
                          rows={4}
                          aria-label={t.aiAnswer}
                          placeholder={t.pasteHere}
                          className="w-full bg-background/50 border border-foreground/10 rounded-lg p-2 font-mono text-[11px] focus:outline-none focus:ring-2 ring-primary/50"
                        />
                        <button
                          onClick={importPasted}
                          disabled={!pasted.trim()}
                          className="py-2.5 rounded-xl bg-foreground/10 font-bold disabled:opacity-50"
                        >
                          {t.importAnswer}
                        </button>
                      </div>
                    </details>
                  </div>
                )}
              </>
            )}
    </Modal>
  );
}
