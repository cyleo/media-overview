# Media Overview

A self-hosted tracker for the games, films, music, books and trading cards you own, on a shelf or in a
store account. Photograph a whole shelf and the app recognises every spine, skips what you already have,
fetches covers, and keeps purchase prices so you see what the collection cost.

Built for one household on a home server. Single user, no accounts: see [Access](#access).

![Dashboard](docs/screenshots/dashboard.webp)

## Screenshots

The screenshots use a made-up demo collection.

| Insights | Drill down (Games, by platform) |
|---|---|
| ![Insights: spend per category and per year](docs/screenshots/insights.webp) | ![Insights after clicking Games](docs/screenshots/insights-drilldown.webp) |
| **Category page with filters and sorting** | **Item details** |
| ![Games sorted by price](docs/screenshots/category.webp) | ![Item details with score and synopsis](docs/screenshots/item.webp) |
| **Dutch interface, light theme** | **Phone** |
| ![Dashboard in Dutch](docs/screenshots/dashboard-nl-light.webp) | <img src="docs/screenshots/mobile.webp" alt="Games on a phone" width="260"> |

## Features

- **Snap a shelf.** One photo can contain one item or twenty. A vision model reads every cover or spine,
  and each result is checked against your collection. Items you already own start unchecked, so you
  usually just tap *Save*.
- **Use your own AI app.** Prefer the Gemini or Claude app on your phone? Copy the built-in prompt, send it
  with your photo, and paste the answer back. You get the same review screen.
- **Duplicates handled.** Matching uses the barcode, a cleaned title ("NSW2 ZELDA OCARINA OF TIME NL"
  matches "The Legend of Zelda: Ocarina of Time"), the platform and the type of copy. A second invoice
  merges into the item it belongs to instead of creating a copy.
- **Covers, clean names, a score and a synopsis, automatically:**
  - Games: [IGDB](https://www.igdb.com)
  - Films and box sets: [TMDB](https://www.themoviedb.org)
  - Books and comics: [Open Library](https://openlibrary.org), then Apple Books and the Dutch national
    library catalogue (KB) with Biblion covers
  - Music: [MusicBrainz](https://musicbrainz.org) / Cover Art Archive
  - Magic: The Gathering cards: [Scryfall](https://scryfall.com)
- **Find a cover yourself.** When the lookup finds nothing or the wrong edition, *Find cover* in the
  item's detail screen searches the same sources with your own words, on every platform. Pick a result
  (optionally with its name), or upload an own image.
- **Box sets know their contents.** *"22 of 26 films — Missing: Skyfall, Spectre…"*. Untick what
  your edition lacks. Search finds the box when you search for a film inside it.
- **Digital games.** Mark a library screenshot as digital and tie it to a store account. A digital copy
  only matches digital copies on the same account.
- **What it's worth.** Collection value counts physical items only. Spending is split into physical and
  digital per account, with spending per month.
- **Insights.** The `/insights` page (data from `GET /api/analytics/insights`) shows where the money went:
  spend per category as a donut (switch between amount and number of items), spend per year or, once you
  pick a year, per month, top stores, physical versus digital, and the most expensive items. Filter by
  category, year and copy type. Click a slice to drill down (category, then platform, then store; stores,
  physical/digital and years work too); the steps show as a trail you can remove one by one. Totals only
  count items that have a price, and the page says how many have none.
- **Category pages.** Filter by platform, physical/digital, store, and with or without a price. Choose
  between nine sort orders (title, platform, price, release year, purchase date, rating, recently added);
  items with a missing value always sort last, and the choice is remembered per category. A summary line
  shows the item count and what the visible items cost. The filter panel collapses.
- **One colour per platform.** Cover borders and charts use the same colour for the same platform or
  category, so "PS5" is the same blue everywhere (`frontend/src/lib/colors.ts`).
- **Known platforms under one name.** "Switch" and "Nintendo Switch" end up as one platform, on import
  and on edit (`dedupe.canonical_platform`), so filters and charts do not split one platform in two.
- **Edition and condition:** Steelbook, collector's, sealed / complete / loose / digital.
- **Locations.** Name the shelves and boxes under Settings; deleting one keeps its items and clears their
  location. Photos and covers no item uses any more are cleaned up automatically after 24 hours.
- **PWA.** Install it on your phone and use the camera directly.
- **English and Dutch.** The interface follows the browser language; switch it in the sidebar or under Settings.
  Amounts and dates follow the chosen language too.
- **Integrations.** Webhook for Paperless-ngx/n8n, a Google Sheets import, JSON/CSV export, and an MCP
  endpoint so an AI assistant can search and add items.

## Quick start

```bash
cp .env.example .env        # optional: set APP_PASSWORD, keys
docker compose up --build -d
```

Open `http://<host>:3000`. Then, under **Settings**:

1. Pick a **vision provider** for Snap (Gemini is the default) and enter its key:
   - Gemini: direct, with an API key from Google AI Studio.
   - OpenRouter.
   - A [LiteLLM](https://github.com/BerriAI/litellm) proxy.
   - Ollama with a local vision model.
2. Optionally add **cover keys**:
   - TMDB for films and box sets.
   - IGDB (a Twitch client ID and secret) for games.

   The book, music and card sources need no key.

API keys are write-only: once saved, the app only shows `••••` plus the last four characters.

The backend runs as uid 1000. Using a bind mount instead of the named volumes? Make it writable first:
`chown -R 1000:1000 <dir>`.

## Access

There are no user accounts, so anyone who can reach the app can change or delete your collection.
Choose one of these:

- **Recommended:** run it behind your own login proxy (Authelia, Authentik, oauth2-proxy, Tailscale,
  a VPN).
- **Built-in:** set `APP_PASSWORD` (and optionally `APP_USER`, default `admin`) in `.env`. The whole app
  then asks for that password (HTTP Basic). Use it only over HTTPS.

The Paperless webhook (`POST /api/sync/webhook`) is protected by its own `WEBHOOK_TOKEN` and is
disabled while that is empty.

## Configuration

All settings are optional. See [`.env.example`](.env.example).

| Variable | Purpose |
|---|---|
| `APP_PASSWORD`, `APP_USER` | Built-in password, see [Access](#access) |
| `DATABASE_URL` | SQLite by default; any SQLAlchemy URL works (PostgreSQL tested) |
| `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `LITELLM_API_KEY` | Fallbacks for keys not set in Settings |
| `TMDB_API_KEY`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET` | Fallbacks for cover keys not set in Settings |
| `INTERNAL_API_URL` | Backend address for the frontend's `/api` rewrite (default `http://media-overview-backend:8000`). Build-time: run `docker compose up --build -d` after changing it |
| `SNAP_MODEL` | Gemini model for Snap (default `gemini-3.8-flash`) |
| `WEBHOOK_TOKEN` | Enables the Paperless/n8n webhook |
| `CORS_ORIGINS` | Only if you serve the frontend from another origin than the API |

### Paperless-ngx / n8n webhook

Send one JSON item per purchase. `title` is required; everything else is optional:

```bash
curl -X POST http://<host>:3000/api/sync/webhook \
  -H "X-Webhook-Token: $WEBHOOK_TOKEN" -H "Content-Type: application/json" \
  -d '{"title": "Astro Bot", "platform": "PS5", "media_type": "Games",
       "purchase_price": 59.99, "purchase_date": "2026-11-01", "store": "Coolblue",
       "external_ref": "paperless:1234:1", "receipt_url": "https://paperless.example.com/documents/1234/"}'
```

`external_ref` makes re-sending harmless. It must identify one purchased item, not a whole document: for
an invoice with three products send three calls with three refs (document id plus line number). A ref
starting with `paperless` is filed as a Paperless source. Empty strings count as "not given".

### MCP

`POST /mcp` exposes the `search_media` and `add_media` tools (MCP over streamable HTTP). With
`APP_PASSWORD` set, the client must send the same Basic credentials. `add_media` also takes
`completeness` (sealed, complete, loose, digital) and `account`; `search_media` returns both.

## Ideas

Candidate features and things deliberately left out are in [docs/ideas.md](docs/ideas.md).

## Development

```bash
# backend (Python 3.12, uv)
cd backend
uv sync --extra test
uv run uvicorn main:app --reload --port 8000
uv run --with pytest pytest -q
uvx ruff check . && uvx ruff format --check .

# frontend (Node 22)
cd frontend
npm install
INTERNAL_API_URL=http://localhost:8000 npm run dev   # proxies /api to the backend
npm test && npm run lint && npx tsc --noEmit
```

Database migrations (Alembic) run automatically when the backend starts. The architecture and the
rules for contributors and coding agents are in [AGENTS.md](AGENTS.md).

## Credits

Cover art and metadata come from the services above, under their own terms. This product uses the TMDB
API but is not endorsed or certified by TMDB. Card images are provided by Scryfall; Media Overview is not
produced by or endorsed by Scryfall or Wizards of the Coast. Game data comes from IGDB.com. Book data
comes from Open Library, the Apple Books search API and the KB (Koninklijke Bibliotheek) catalogue.

## License

[MIT](LICENSE)
