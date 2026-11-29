/** Words and labels used on several screens. Category labels follow CATEGORIES in lib/media.ts (by slug). */
const en = {
  categories: {
    games: { label: "Games", blurb: "Your games, on disc, cartridge and digital." },
    movies: { label: "Movies & TV", blurb: "Your films and series on disc." },
    books: { label: "Books & Comics", blurb: "Your books and comics." },
    music: { label: "Music", blurb: "Vinyl, CDs and other records." },
    collectibles: { label: "Collectibles", blurb: "Trading cards and other collectibles." },
  } as Record<string, { label: string; blurb: string }>,
  /** media_type values (Games, Movies, ...) as shown to the user; "Other" included. */
  mediaTypes: {
    Games: "Games",
    Movies: "Movies & TV",
    Books: "Books & Comics",
    Music: "Music",
    Collectibles: "Collectibles",
    Other: "Other",
  } as Record<string, string>,
  completeness: {
    sealed: "Sealed",
    complete: "Complete in box",
    loose: "Loose (disc/cart only)",
    digital: "Digital",
  } as Record<string, string>,
  physical: "Physical",
  digital: "Digital",
  all: "All",
  save: "Save",
  cancel: "Cancel",
  close: "Close",
  delete: "Delete",
  edit: "Edit",
  retry: "Retry",
  loading: "Loading…",
  clearFilters: "Clear filters",
  items: (n: number) => (n === 1 ? "1 item" : `${n} items`),
  language: "Language",
};

const nl: typeof en = {
  categories: {
    games: { label: "Games", blurb: "Je games, op disc, cartridge en digitaal." },
    movies: { label: "Films & series", blurb: "Je films en series op disc." },
    books: { label: "Boeken & strips", blurb: "Je boeken en strips." },
    music: { label: "Muziek", blurb: "Vinyl, cd's en andere platen." },
    collectibles: { label: "Verzamelobjecten", blurb: "Ruilkaarten en andere verzamelobjecten." },
  },
  mediaTypes: {
    Games: "Games",
    Movies: "Films & series",
    Books: "Boeken & strips",
    Music: "Muziek",
    Collectibles: "Verzamelobjecten",
    Other: "Overig",
  },
  completeness: {
    sealed: "Geseald",
    complete: "Compleet in doos",
    loose: "Los (alleen disc/cartridge)",
    digital: "Digitaal",
  },
  physical: "Fysiek",
  digital: "Digitaal",
  all: "Alles",
  save: "Opslaan",
  cancel: "Annuleren",
  close: "Sluiten",
  delete: "Verwijderen",
  edit: "Bewerken",
  retry: "Opnieuw",
  loading: "Laden…",
  clearFilters: "Filters wissen",
  items: (n: number) => (n === 1 ? "1 item" : `${n} items`),
  language: "Taal",
};

const common = { en, nl };
export default common;
