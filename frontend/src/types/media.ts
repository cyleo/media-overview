export interface Location {
  id: string;
  name: string;
}

/** A film of a box set; owned=false means it is not in this box. */
export interface ContentEntry {
  title: string;
  year?: number | null;
  owned: boolean;
}

export interface MediaItem {
  id?: string;
  title: string;
  platform?: string | null;
  media_type?: string | null;
  year?: number | null;
  purchase_price?: number | null;
  current_value?: number | null;
  purchase_date?: string | null;
  store?: string | null;
  location_id?: string | null;
  barcode?: string | null;
  image_url?: string | null;
  edition?: string | null;
  completeness?: "sealed" | "complete" | "loose" | "digital" | null;
  creator?: string | null;
  rating?: number | null;
  summary?: string | null;
  external_url?: string | null;
  account?: string | null;
  contents?: ContentEntry[] | null;
  source?: string | null;
  external_ref?: string | null;
  receipt_url?: string | null;
  force?: boolean;
  merged?: boolean;
  item_id?: string | null;
  already_in_collection?: boolean;
  match_reason?: string | null;
  existing_item?: MediaItem | null;
  created_at?: string;
  updated_at?: string;
}

/** A result of the manual cover search (GET /api/media/{id}/cover-search). */
export interface CoverCandidate {
  title: string;
  image_url: string;
  year?: number | null;
  creator?: string | null;
  external_url?: string | null;
  rating?: number | null;
  summary?: string | null;
  source?: string | null;
}

export interface MediaAnalytics {
  total_items: number;
  total_collection_value: number;
  total_spent: number;
  currency_symbol: string;
  by_category: Record<string, number>;
  by_platform: Record<string, number>;
  spend_by_month: { month: string; spent: number; items: number }[];
  undated_items: number;
  valued_items: number;
  physical_spent?: number;
  digital_spent?: number;
  physical_items?: number;
  digital_items?: number;
  digital_by_account?: Record<string, number>;
}

/** GET /api/analytics/insights?media_type=&year=&copy= (all optional). Money uses the item's own price. */
export interface MediaInsights {
  currency_symbol: string;
  /** Purchase years for the year selector; ignores the year filter. */
  years: number[];
  totals: {
    items: number;
    priced: number;
    spent: number;
    average: number | null;
    median: number | null;
    free: number;
    undated: number;
  };
  /** First of media_type, platform, store whose filter is not set ("platform" when all three are). */
  split_by: "media_type" | "platform" | "store";
  /** Spent desc, at most 7 entries plus "Other" last. */
  split: { key: string; items: number; priced: number; spent: number }[];
  timeline: {
    granularity: "year" | "month";
    keys: string[];
    /** period: "2010" or "2026-03"; spent per split key. */
    points: { period: string; items: number; spent: Record<string, number> }[];
  };
  /** Top 10 plus "Other stores" last. */
  by_store: { key: string; items: number; spent: number }[];
  by_copy: { key: "physical" | "digital"; items: number; spent: number }[];
  /** The 10 most expensive items. */
  top_items: Pick<
    MediaItem,
    "id" | "title" | "media_type" | "platform" | "purchase_price" | "purchase_date" | "image_url" | "completeness"
  >[];
}

export interface AppSettings {
  id?: number;
  gemini_api_key?: string | null;
  openrouter_api_key?: string | null;
  litellm_api_key?: string | null;
  litellm_base_url?: string | null;
  litellm_model?: string | null;
  ai_provider: "gemini" | "openrouter" | "ollama" | "litellm";
  ollama_base_url?: string | null;
  ollama_model?: string | null;
  currency_symbol?: string;
  google_sheet_url?: string | null;
  tmdb_api_key?: string | null;
  igdb_client_id?: string | null;
  igdb_client_secret?: string | null;
}

export interface ItemSource {
  id: string;
  source: string;
  image_url?: string | null;
  receipt_url?: string | null;
  mail_url?: string | null;
  mail_archive_url?: string | null;
  purchase_date?: string | null;
  purchase_price?: number | null;
  store?: string | null;
  created_at: string;
}
