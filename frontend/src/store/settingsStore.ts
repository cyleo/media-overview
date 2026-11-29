import { useMemo } from "react";
import { create } from "zustand";
import { AppSettings, Location } from "@/types/media";
import { fetchApi, errorMessage } from "@/lib/api";

interface SettingsState {
  settings: AppSettings;
  /** False until the server answered: a form must not save defaults over real settings. */
  loaded: boolean;
  isLoading: boolean;
  error: string | null;
  locations: Location[];
  /** Bumped after a save outside a page (Snap); pages refetch when it changes. */
  collectionVersion: number;
  bumpCollection: () => void;
  fetchSettings: () => Promise<void>;
  updateSettings: (newSettings: Partial<AppSettings>) => Promise<void>;
  fetchLocations: () => Promise<void>;
}

/** App-wide settings and locations, loaded once by the Sidebar (it is on every page). */
export const useSettingsStore = create<SettingsState>((set, get) => ({
  settings: { ai_provider: "gemini", currency_symbol: "€" },
  loaded: false,
  isLoading: false,
  error: null,
  locations: [],
  collectionVersion: 0,
  bumpCollection: () => set((s) => ({ collectionVersion: s.collectionVersion + 1 })),

  fetchSettings: async () => {
    set({ isLoading: true, error: null });
    try {
      set({ settings: await fetchApi<AppSettings>("/api/settings/"), loaded: true, isLoading: false });
    } catch (err) {
      set({ error: errorMessage(err), isLoading: false });
    }
  },

  // Throws on failure; the caller shows the message (`error` is only for loading).
  updateSettings: async (newSettings) => {
    set({ isLoading: true });
    try {
      const data = await fetchApi<AppSettings>("/api/settings/", {
        method: "POST",
        body: JSON.stringify({ ...get().settings, ...newSettings }),
      });
      set({ settings: data });
    } finally {
      set({ isLoading: false });
    }
  },

  fetchLocations: async () => {
    try {
      set({ locations: await fetchApi<Location[]>("/api/locations/") });
    } catch (err) {
      console.warn("Failed to load locations", err);
    }
  },
}));

export const useCurrency = () => useSettingsStore((s) => s.settings.currency_symbol) || "€";

/** Location id -> name, for cards. */
export const useLocationNames = () => {
  const locations = useSettingsStore((s) => s.locations);
  return useMemo(() => new Map(locations.map((l) => [l.id, l.name])), [locations]);
};
