/** Texts of the dashboard screen. Keep en and nl in the same shape; nl is checked against en. */
const en = {
  searchPlaceholder: "Search your whole collection...",
  searchLabel: "Search your collection",
  searchResults: "Search results",
  contains: (m: string) => `Contains: ${m}`,
  searchFailed: (e: string) => `Search failed: ${e}`,
  nothingFound: (q: string) => `Nothing found for “${q}”`,
  searching: "Searching…",
  connectFailed: "Failed to connect to backend server",
  totalValue: "Total Collection Value",
  physicalSuffix: " (physical)",
  totalSpent: (v: string) => `Total Spent: ${v}`,
  physicalDigital: (p: string, d: string, accounts: string) => `Physical ${p} · Digital ${d} (${accounts})`,
  noValues: "No current values entered yet: value = purchase price.",
  someValued: (n: number, total: number) => `${n} of ${total} items valued at purchase price.`,
  spentPerMonth: "Spent per month",
  itemsCount: (n: number | string) => `${n} Items`,
  withoutDate: (n: number) => `${n} without purchase date`,
  spent: "Spent",
  recentlyAdded: "Recently Added",
  loadingCollection: "Loading collection...",
};

const nl: typeof en = {
  searchPlaceholder: "Zoek in je hele collectie...",
  searchLabel: "Zoek in je collectie",
  searchResults: "Zoekresultaten",
  contains: (m) => `Bevat: ${m}`,
  searchFailed: (e) => `Zoeken mislukt: ${e}`,
  nothingFound: (q) => `Niets gevonden voor “${q}”`,
  searching: "Zoeken…",
  connectFailed: "Geen verbinding met de server",
  totalValue: "Totale waarde collectie",
  physicalSuffix: " (fysiek)",
  totalSpent: (v) => `Totaal uitgegeven: ${v}`,
  physicalDigital: (p, d, accounts) => `Fysiek ${p} · Digitaal ${d} (${accounts})`,
  noValues: "Nog geen actuele waarden ingevuld: waarde = aankoopprijs.",
  someValued: (n, total) => `${n} van ${total} items gewaardeerd op aankoopprijs.`,
  spentPerMonth: "Uitgegeven per maand",
  itemsCount: (n) => `${n} items`,
  withoutDate: (n) => `${n} zonder aankoopdatum`,
  spent: "Uitgegeven",
  recentlyAdded: "Onlangs toegevoegd",
  loadingCollection: "Collectie laden...",
};

const dashboard = { en, nl };
export default dashboard;
