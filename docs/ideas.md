# Ideas

Candidate features, not commitments. Each entry says what it is, the gap it fills, a rough effort, and what
is still open. Back to the [README](../README.md).

## 1. Status per item and a wishlist (recommended first)

**What.** One status field per item: backlog, playing, finished, watched (or read), plus a wishlist state
for things you do not own yet, with a filter for each. Insights gains "unplayed games and what they cost".
Snap and search say "on your wishlist" instead of "already owned" when the match is a wishlist item.

**Why.** The app knows what you own and what it cost, but not whether you used it, and a shop visit has no
answer to "did I want this?".

**Effort.** Small: one column and migration, a filter on the category pages, one more Insights block, a
small change in the matching result.

**Open questions.**
- A wishlist item must not count in collection value or spend totals. Probably a separate state rather
  than a flag on owned items.
- When a wishlist item is bought, it should become the owned item (merge through `find_or_merge`), not a
  duplicate.

## 2. Media server link

**What.** Look items up in Plex or Jellyfin (films, series), Kavita or Calibre-Web (books) and Music
Assistant (music). Show an "also in your library" badge, watched or read status, and an Insights line such
as "12 of 40 discs ripped".

**Why.** Many owners keep a physical copy and a ripped one. Today the app cannot tell which discs are
already in the media server, and which are not.

**Effort.** Medium: one lookup module that runs on the existing background worker, plus an API token per
server in Settings.

**Open questions.**
- Matching by title and year across systems is fuzzy; barcodes and IDs (TMDB, MusicBrainz) are safer when
  the server exposes them.
- It can fill part of idea 1 automatically (watched or read status).

## 3. Market value

**What.** Fetch a current value per item: Discogs for vinyl and CD (free personal token), PriceCharting
for games and films (paid API, prices in USD, US market). Store the value with a date, and draw a
collection-value-over-time chart.

**Why.** "Collection value" falls back to the purchase price today, which says little about a collectible
that has gained or lost value.

**Effort.** Medium: a lookup module per source, a table for dated values, one chart.

**Open questions.**
- PriceCharting is paid and US-centric; is it worth it for a European collection?
- Condition and edition matter a lot for value. The existing "sealed / complete / loose" field helps but
  does not map one to one onto the sources' grades.
- Currency conversion, and how often to refresh without hitting rate limits.

## 4. Price alerts for wishlist items

**What.** A scheduled check (n8n or any scheduler) that sends a notification through ntfy when a wishlist
item drops below a threshold. IsThereAnyDeal (free API) covers PC games; for everything else you set the
threshold yourself and a source supplies the price.

**Why.** Waiting for a sale is manual work today.

**Effort.** Small to medium once idea 1 exists; the scheduler and the notification are existing tools.

**Open questions.**
- Needs idea 1 (a wishlist).
- Which price source for non-PC items? Without one, the alert only works for PC games.

## 5. Barcode scanning in the PWA

**What.** Scan a barcode with the phone camera for a fast "do I own this?" in a shop. Use `BarcodeDetector`
on Android Chrome and a small library such as zxing for iOS Safari.

**Why.** Standing in a shop, typing a title is slower than scanning.

**Effort.** Small to medium. The backend already matches on barcode, so this is mostly a camera view and a
call to the search endpoint.

**Open questions.**
- Low priority: search and Snap cover most of this need.
- A fallback library adds weight to the frontend bundle; load it only on iOS.

## 6. Hide unused fields

**What.** Keep the locations and condition fields out of the edit form until the owner has used them once
(for example, until a location exists under Settings).

**Why.** Most owners use a few fields. A calmer form makes the common edit faster.

**Effort.** Small.

**Open questions.** How a person turns the fields back on without hunting: probably a setting.

## Deliberately skipped

- **Lending tracker.** Only useful if you lend items out; a note field covers the rare case.
- **Insurance report.** A home inventory app such as Homebox does this better.
- **Social features, sharing, multi-user.** The app is built for one household; adding accounts changes
  the whole access model.
- **Selling or marketplace.** Listing and shipping are a different product.
- **Home Assistant integration.** No clear use that is not already covered by the API or MCP endpoint.
