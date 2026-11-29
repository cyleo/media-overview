import { Gamepad2, Disc3, BookOpen, Music, Layers, type LucideIcon } from "lucide-react";
import { API_BASE_URL } from "@/lib/api";
import { MediaItem } from "@/types/media";
import { MediaItemProps } from "@/components/MediaCard";

// One list drives the nav, the /category/[slug] pages and the category pickers.
export const CATEGORIES: { slug: string; mediaType: string; label: string; blurb: string; icon: LucideIcon }[] = [
  { slug: "games", mediaType: "Games", label: "Games", blurb: "Your games, on disc, cartridge and digital.", icon: Gamepad2 },
  { slug: "movies", mediaType: "Movies", label: "Movies & TV", blurb: "Your films and series on disc.", icon: Disc3 },
  { slug: "books", mediaType: "Books", label: "Books & Comics", blurb: "Your books and comics.", icon: BookOpen },
  { slug: "music", mediaType: "Music", label: "Music", blurb: "Vinyl, CDs and other records.", icon: Music },
  { slug: "collectibles", mediaType: "Collectibles", label: "Collectibles", blurb: "Trading cards and other collectibles.", icon: Layers },
];

export const MEDIA_TYPES = [...CATEGORIES.map((c) => c.mediaType), "Other"];

export const COMPLETENESS: Record<string, string> = {
  sealed: "Sealed",
  complete: "Complete in box",
  loose: "Loose (disc/cart only)",
  digital: "Digital",
};

export const assetUrl = (u?: string | null) => (u ? (u.startsWith("http") ? u : `${API_BASE_URL}${u}`) : undefined);

/** API item -> card props. Missing data stays missing: no placeholder year or stock photo. */
export function toCard(item: MediaItem, locations?: Map<string, string>): MediaItemProps {
  return {
    id: item.id?.toString() || Math.random().toString(),
    title: item.title,
    platform: item.platform || "",
    year: item.year ?? undefined,
    imageUrl: assetUrl(item.image_url),
    category: item.media_type || "Other",
    purchasePrice: item.purchase_price ?? undefined,
    locationId: item.location_id ?? undefined,
    locationName: item.location_id ? locations?.get(item.location_id) : undefined,
    store: item.store ?? undefined,
    edition: item.edition ?? undefined,
    completeness: item.completeness ?? undefined,
    creator: item.creator ?? undefined,
    rating: item.rating ?? undefined,
    summary: item.summary ?? undefined,
    externalUrl: item.external_url ?? undefined,
    account: item.account ?? undefined,
  };
}
