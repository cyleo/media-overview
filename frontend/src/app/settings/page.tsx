"use client";

import { useState, useEffect, type ReactNode } from "react";
import { Save, Shield, MapPin, Plus, Trash2, Cpu, CheckCircle2, AlertCircle, RefreshCw, FileSpreadsheet, DollarSign, Image as ImageIcon, ExternalLink } from "lucide-react";
import { useSettingsStore } from "@/store/settingsStore";
import { motion, AnimatePresence } from "framer-motion";
import { fetchApi, errorMessage } from "@/lib/api";
import { useAction } from "@/lib/useAction";
import { useLang, setLang, useT, type Lang } from "@/lib/i18n";
import { AppSettings, Location, MediaItem } from "@/types/media";

const fieldClass = "bg-foreground/5 border border-foreground/10 rounded-xl p-3 outline-none focus:ring-2 ring-primary text-sm";

// API keys are write-only: the server returns "••••1234". These fields start empty and only a
// typed value is sent, so a new key can never be mixed with the mask.
type Secret = "gemini_api_key" | "openrouter_api_key" | "litellm_api_key" | "tmdb_api_key" | "igdb_client_secret";

function Row({ label, saved, help, children }: { label: string; saved?: boolean; help?: ReactNode; children: ReactNode }) {
  const t = useT("settings");
  return (
    <label className="flex flex-col gap-2">
      <span className="flex justify-between items-center text-sm font-semibold">
        <span className="opacity-60">{label}</span>
        {saved && (
          <span className="text-[10px] bg-green-500/10 text-green-500 px-2 py-0.5 rounded-full font-bold flex items-center gap-1">
            <CheckCircle2 className="w-3 h-3" /> {t.savedOnServer}
          </span>
        )}
      </span>
      {children}
      {help && <span className="text-xs opacity-60">{help}</span>}
    </label>
  );
}

function download(name: string, type: string, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `media_overview_export_${new Date().toISOString().split("T")[0]}.${name}`;
  a.click();
  URL.revokeObjectURL(url);
}

const CSV_COLUMNS = ["id", "title", "platform", "media_type", "creator", "year", "edition", "completeness", "account", "purchase_price", "current_value", "purchase_date", "store", "barcode", "created_at"] as const;

export default function SettingsPage() {
  const t = useT("settings");
  const c = useT("common");
  const lang = useLang();
  const { settings, loaded, isLoading, error, locations, fetchSettings, updateSettings, fetchLocations } = useSettingsStore();

  const [isSaved, setIsSaved] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [form, setForm] = useState<AppSettings>(settings);
  const [newKeys, setNewKeys] = useState<Partial<Record<Secret, string>>>({});
  const patch = (change: Partial<AppSettings>) => setForm((prev) => ({ ...prev, ...change }));

  const [coverLoading, setCoverLoading] = useState(false);
  const [coverResult, setCoverResult] = useState<string | null>(null);

  const [syncLoading, setSyncLoading] = useState(false);
  const [syncResult, setSyncResult] = useState<string | null>(null);

  const [newLocation, setNewLocation] = useState("");
  const { error: locationError, run: runLocation } = useAction();

  useEffect(() => {
    fetchSettings();
  }, [fetchSettings]);

  useEffect(() => {
    setForm(settings);
  }, [settings]);

  const handleSave = async () => {
    setSaveError(null);
    try {
      // `form` still holds the masked keys, which the server reads as "unchanged".
      await updateSettings({ ...form, ...Object.fromEntries(Object.entries(newKeys).filter(([, v]) => v?.trim())) });
      setNewKeys({});
      setIsSaved(true);
      setTimeout(() => setIsSaved(false), 3000);
    } catch (err) {
      setSaveError(errorMessage(err) || t.saveFailed);
    }
  };

  const secretInput = (field: Secret, label: string, placeholder: string, help?: ReactNode) => (
    <Row key={field} label={label} saved={!!settings[field]} help={help}>
      <input
        type="password"
        autoComplete="off"
        placeholder={settings[field] || placeholder}
        value={newKeys[field] ?? ""}
        onChange={(e) => setNewKeys((prev) => ({ ...prev, [field]: e.target.value }))}
        className={`${fieldClass} font-mono`}
      />
    </Row>
  );
  const textInput = (field: "litellm_base_url" | "litellm_model" | "ollama_base_url" | "ollama_model" | "google_sheet_url" | "igdb_client_id", label: string, placeholder: string, help?: ReactNode) => (
    <Row key={field} label={label} help={help}>
      <input
        type="text"
        placeholder={placeholder}
        value={form[field] || ""}
        onChange={(e) => patch({ [field]: e.target.value })}
        className={`${fieldClass} font-mono`}
      />
    </Row>
  );
  const openLink = (href: string) => (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-primary font-semibold inline-flex items-center gap-1">
      {t.open} <ExternalLink className="w-3 h-3" />
    </a>
  );

  const handleSyncSheets = async () => {
    setSyncLoading(true);
    setSyncResult(null);
    try {
      const res = await fetchApi<{ status: string; message: string; imported_count: number }>("/api/sync/sheets", {
        method: "POST",
      });
      setSyncResult(res.message);
    } catch (err) {
      setSyncResult(t.syncError(errorMessage(err)));
    } finally {
      setSyncLoading(false);
    }
  };

  const handleAddLocation = () =>
    runLocation(async () => {
      await fetchApi("/api/locations/", { method: "POST", body: JSON.stringify({ name: newLocation }) });
      setNewLocation("");
      await fetchLocations();
    });

  const handleDeleteLocation = async (loc: Location) => {
    if (!confirm(t.confirmDeleteLocation(loc.name))) return;
    await runLocation(async () => {
      await fetchApi(`/api/locations/${loc.id}`, { method: "DELETE" });
      await fetchLocations();
    });
  };

  const handleBackfillCovers = async () => {
    setCoverLoading(true);
    setCoverResult(null);
    try {
      const res = await fetchApi<{ pending: number }>("/api/media/enrich-missing", { method: "POST" });
      setCoverResult(t.coverLookingUp(res.pending));
    } catch (err) {
      setCoverResult(t.syncError(errorMessage(err)));
    } finally {
      setCoverLoading(false);
    }
  };

  const handleExport = async (format: "json" | "csv") => {
    try {
      const items = await fetchApi<MediaItem[]>("/api/media/");
      if (format === "json") return download("json", "application/json", JSON.stringify(items, null, 2));
      // A leading = + - @ (or tab/CR) would run as a formula in Excel/Sheets: prefix a quote.
      const cell = (v: unknown) => {
        const s = String(v ?? "");
        return `"${(/^[=+\-@\t\r]/.test(s) ? "'" + s : s).replace(/"/g, '""')}"`;
      };
      const rows = items.map((item) => CSV_COLUMNS.map((col) => cell(item[col])).join(","));
      download("csv", "text/csv", [CSV_COLUMNS.join(","), ...rows].join("\n"));
    } catch (err) {
      alert(t.exportFailed + errorMessage(err));
    }
  };

  return (
    <div className="flex flex-col gap-8 max-w-4xl mx-auto w-full pb-20">
      <header className="flex flex-col gap-2 pt-4 md:pt-8 text-primary">
        <h1 className="text-3xl md:text-5xl font-bold tracking-tight">{t.title}</h1>
        <p className="text-foreground/60 text-lg font-medium">{t.subtitle}</p>
      </header>

      {error && (
        <div className="p-4 rounded-2xl bg-red-500/10 border border-red-500/20 text-red-500 flex items-center gap-3">
          <AlertCircle className="w-5 h-5 flex-shrink-0" />
          <p className="text-sm font-medium">{t.loadError(error)}</p>
        </div>
      )}

      {saveError && (
        <div className="p-4 rounded-2xl bg-red-500/10 border border-red-500/20 text-red-500 flex items-center gap-3">
          <AlertCircle className="w-5 h-5 flex-shrink-0" />
          <p className="text-sm font-medium">{saveError}</p>
        </div>
      )}

      <div className="flex flex-col gap-6">
        <section className="glass-panel p-6 md:p-8 rounded-3xl flex flex-col gap-6">
          <Row label={c.language} help={t.languageHelp}>
            <select value={lang} onChange={(e) => setLang(e.target.value as Lang)} className={fieldClass}>
              <option value="en">{t.english}</option>
              <option value="nl">{t.dutch}</option>
            </select>
          </Row>
        </section>

        <section className="glass-panel p-6 md:p-8 rounded-3xl flex flex-col gap-6">
          <div className="flex items-center gap-3 text-primary">
            <DollarSign className="w-6 h-6" />
            <h2 className="text-xl font-bold">{t.currency}</h2>
          </div>
          <Row label={t.currencySymbol}>
            <select value={form.currency_symbol || "€"} onChange={(e) => patch({ currency_symbol: e.target.value })} className={fieldClass}>
              <option value="€">{t.euro}</option>
              <option value="$">{t.usd}</option>
              <option value="£">{t.gbp}</option>
              <option value="¥">{t.jpy}</option>
            </select>
          </Row>
        </section>

        <section className="glass-panel p-6 md:p-8 rounded-3xl flex flex-col gap-6">
          <div className="flex items-center gap-3 text-primary">
            <Cpu className="w-6 h-6" />
            <h2 className="text-xl font-bold">{t.snapSection}</h2>
          </div>
          <Row label={t.aiProvider}>
            <select
              value={form.ai_provider || "gemini"}
              onChange={(e) => patch({ ai_provider: e.target.value as AppSettings["ai_provider"] })}
              className={fieldClass}
            >
              <option value="gemini">{t.providerGemini}</option>
              <option value="openrouter">OpenRouter</option>
              <option value="litellm">LiteLLM proxy</option>
              <option value="ollama">Ollama (local model)</option>
            </select>
          </Row>
          {form.ai_provider === "gemini" && secretInput("gemini_api_key", t.geminiKey, "AIza...")}
          {form.ai_provider === "openrouter" && secretInput("openrouter_api_key", t.openrouterKey, "sk-or-v1-...")}
          {form.ai_provider === "litellm" && (
            <>
              {secretInput("litellm_api_key", t.litellmKey, "sk-...")}
              {textInput("litellm_base_url", t.litellmUrl, "http://litellm:4000")}
              {textInput("litellm_model", t.modelName, "gemini/gemini-3.8-flash", t.modelHelp)}
            </>
          )}
          {form.ai_provider === "ollama" && (
            <>
              {textInput("ollama_base_url", t.ollamaUrl, "http://host.docker.internal:11434")}
              {textInput("ollama_model", t.ollamaModel, "llava")}
            </>
          )}
        </section>

        <section className="glass-panel p-6 md:p-8 rounded-3xl flex flex-col gap-6">
          <div className="flex items-center gap-3 text-primary">
            <ImageIcon className="w-6 h-6" />
            <h2 className="text-xl font-bold">{t.coverLookup}</h2>
          </div>
          <p className="opacity-70 text-sm font-medium leading-relaxed">
            {t.coverIntro}
          </p>
          {secretInput("tmdb_api_key", t.tmdbKey, t.tmdbPlaceholder, <>
            {t.tmdbHelp}{" "}
            {openLink("https://www.themoviedb.org/settings/api")}
          </>)}
          {textInput("igdb_client_id", t.igdbId, "Twitch Client ID", <>
            {t.igdbIdHelp} {openLink("https://dev.twitch.tv/console/apps")}
          </>)}
          {secretInput("igdb_client_secret", t.igdbSecret, "Twitch Client Secret", t.igdbSecretHelp)}
          <div className="flex flex-wrap items-center gap-4">
            <button
              type="button"
              onClick={handleBackfillCovers}
              disabled={coverLoading}
              className="px-6 py-3 bg-primary text-white rounded-xl font-bold flex items-center gap-2 disabled:opacity-50"
            >
              <RefreshCw className={`w-4 h-4 ${coverLoading ? "animate-spin" : ""}`} />
              {t.fetchCovers}
            </button>
            {coverResult && <span className="text-sm font-semibold text-primary">{coverResult}</span>}
          </div>
          <p className="text-xs opacity-50">{t.saveKeysFirst}</p>
        </section>

        <section className="glass-panel p-6 md:p-8 rounded-3xl flex flex-col gap-6">
          <div className="flex items-center gap-3 text-primary">
            <FileSpreadsheet className="w-6 h-6" />
            <h2 className="text-xl font-bold">{t.sheetsSection}</h2>
          </div>
          <p className="opacity-70 text-sm font-medium leading-relaxed">
            {t.sheetsIntro}
          </p>
          {textInput("google_sheet_url", t.sheetUrl, "https://docs.google.com/spreadsheets/d/your-sheet-id/edit", <>
            {t.sheetColumns} <code>Title</code>, <code>Platform</code>, <code>Category</code>, <code>Year</code>, <code>Price</code>,{" "}
            <code>Store</code>, <code>Location</code>.
          </>)}
          <div className="flex flex-wrap items-center gap-4">
            {/* The server imports the saved URL, so an unsaved edit must be saved first. */}
            <button
              type="button"
              onClick={handleSyncSheets}
              disabled={syncLoading || !settings.google_sheet_url || (form.google_sheet_url || "") !== settings.google_sheet_url}
              className="px-6 py-3 bg-primary text-white rounded-xl font-bold flex items-center gap-2 disabled:opacity-50"
            >
              <RefreshCw className={`w-4 h-4 ${syncLoading ? "animate-spin" : ""}`} />
              {t.importSheet}
            </button>
            {syncResult && <span className="text-sm font-semibold text-primary">{syncResult}</span>}
          </div>
        </section>

        <section className="glass-panel p-6 md:p-8 rounded-3xl flex flex-col gap-6">
          <div className="flex items-center gap-3 text-primary">
            <MapPin className="w-6 h-6" />
            <h2 className="text-xl font-bold">{t.locations}</h2>
          </div>
          <p className="opacity-70 text-sm font-medium leading-relaxed">{t.locationsIntro}</p>
          <ul className="flex flex-col gap-2">
            {locations.map((loc) => (
              <li key={loc.id} className="flex items-center justify-between gap-3 bg-foreground/5 rounded-xl px-4 py-2 text-sm font-semibold">
                <span className="truncate">{loc.name}</span>
                <button
                  type="button"
                  onClick={() => handleDeleteLocation(loc)}
                  aria-label={t.deleteLocation(loc.name)}
                  className="p-2 rounded-lg text-red-500 hover:bg-red-500/10 transition-colors"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </li>
            ))}
          </ul>
          <form
            className="flex gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              handleAddLocation();
            }}
          >
            <input
              type="text"
              value={newLocation}
              onChange={(e) => setNewLocation(e.target.value)}
              placeholder={t.newLocationPlaceholder}
              aria-label={t.newLocationName}
              className={`${fieldClass} flex-1 min-w-0`}
            />
            <button
              type="submit"
              disabled={!newLocation.trim()}
              aria-label={t.addLocation}
              className="px-6 py-3 bg-primary text-white rounded-xl font-bold flex items-center gap-2 disabled:opacity-50"
            >
              <Plus className="w-4 h-4" /> {t.add}
            </button>
          </form>
          {locationError && <p className="text-sm font-semibold text-red-500 whitespace-pre-line">{locationError}</p>}
        </section>

        <section className="glass-panel p-6 md:p-8 rounded-3xl flex flex-col gap-6">
          <div className="flex items-center gap-3 text-primary">
            <Shield className="w-6 h-6" />
            <h2 className="text-xl font-bold">{t.yourData}</h2>
          </div>
          <p className="opacity-70 text-sm font-medium leading-relaxed">{t.dataIntro}</p>
          <div className="flex gap-4">
            <button onClick={() => handleExport("json")} className="px-6 py-3 bg-foreground/5 hover:bg-foreground/10 rounded-xl font-bold transition-colors">
              {t.exportJson}
            </button>
            <button onClick={() => handleExport("csv")} className="px-6 py-3 bg-foreground/5 hover:bg-foreground/10 rounded-xl font-bold transition-colors">
              {t.exportCsv}
            </button>
          </div>
        </section>

        <div className="relative">
          <button
            onClick={handleSave}
            disabled={isSaved || isLoading || !loaded}
            className="mt-4 w-full py-4 bg-primary text-white rounded-2xl font-bold shadow-lg hover:scale-[1.01] active:scale-[0.99] transition-all flex items-center justify-center gap-2 disabled:opacity-50"
          >
            <AnimatePresence mode="wait">
              {isSaved ? (
                <motion.div
                  key="saved"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  className="flex items-center gap-2"
                >
                  <CheckCircle2 className="w-5 h-5 text-white" />
                  <span>{t.settingsSaved}</span>
                </motion.div>
              ) : (
                <motion.div
                  key="save"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  className="flex items-center gap-2"
                >
                  {isLoading ? <RefreshCw className="w-5 h-5 animate-spin" /> : <Save className="w-5 h-5 text-white" />}
                  <span>{!loaded ? c.loading : isLoading ? t.saving : t.saveSettings}</span>
                </motion.div>
              )}
            </AnimatePresence>
          </button>
        </div>
      </div>
    </div>
  );
}
