# AGENTS.md

Guide for contributors and coding agents. Features and setup are in the [README](README.md).

## Layout

| Path | What |
|---|---|
| `backend/main.py` | FastAPI app. Runs Alembic migrations on start; mounts `/uploads`; optional password (`auth.py`) |
| `backend/models.py` | SQLModel tables (`MediaItem`, `ItemSource`, `Location`, `AppSettings`) and request/response models |
| `backend/dedupe.py` | `find_or_merge`, the only way items are created or merged; matching rules; search |
| `backend/enrich.py` | What an item needs (`needs_*`), `enrich_item` (lookup → cover → meta → rename/merge), single background worker |
| `backend/lookup_*.py` | Cover and canonical-name lookups, each returning a `Hit`: `lookup_games` (IGDB, Scryfall), `lookup_tmdb` (films, TV seasons, collections/box sets), `lookup_books` (Open Library, Apple Books, KB + Biblion), `lookup_music` (MusicBrainz); `lookup_match` (`search_title`, `_best`); `lookup_http` (throttle, 429/503 retry, client, keys) |
| `backend/covers.py` | Cover download (redirect allowlist, 8 MB limit) and storage, manual cover search / pick / upload, `sweep_uploads` |
| `backend/ai_service.py` | Snap prompt (`SNAP_PROMPT`), vision call (Gemini, OpenRouter, LiteLLM or Ollama, chosen in Settings), `parse_snap_json` |
| `backend/routes_*.py` | REST API (`/api/media`, `/api/settings`, `/api/analytics`, `/api/sync`, `/api/locations`) and MCP (`/mcp`) |
| `backend/alembic/versions/` | Migrations, one linear chain |
| `frontend/src/app/` | Next.js App Router pages: dashboard + search, `category/[slug]` (filters, sort from `lib/sort.ts`), `insights` (spend charts from `GET /api/analytics/insights`, chart parts in `components/insights/`), settings (keys, locations, export) |
| `frontend/src/components/` | `CameraUpload` (snap / paste / review / save), `ItemModal` (detail, edit, box-set contents), `CoverSearch` (manual cover search, pick or upload), `ui.tsx` (`Field`, `Modal`, `inputClass`: use these for every form and dialog) |
| `frontend/src/lib/i18n.ts`, `frontend/src/i18n/` | Language (EN/NL, per browser, switch in the sidebar and Settings), `useT(area)`, one message file per screen |
| `frontend/src/store/settingsStore.ts` | Settings, currency and locations, loaded once by the Sidebar |
| `frontend/src/proxy.ts` | Optional password for pages (same `APP_PASSWORD` as the backend) |
| `frontend/public/sw.js` | Service worker: pages network-first, hashed `/_next/static` cache-first |

The browser calls `/api/*` on the frontend origin. Next.js rewrites it to the backend (`INTERNAL_API_URL`,
default `http://media-overview-backend:8000`), so the backend needs no public port and no CORS.

## Rules

- Create and merge items only through `dedupe.find_or_merge`. Every entry point uses it: UI, Snap,
  webhook, Sheets and MCP. A new matching rule goes there, with a test, never in a route.
- Matching order: `external_ref` → barcode (same copy kind) → title within the same media type, platform
  and copy kind (physical, or digital per account). Weak title matches count only when exactly one item
  fits: an unknown platform (`None`/`Physical`) or media type, a title cut off with "...", and a PC key
  joining the one digital PC copy.
- An `ItemSource` is a document (order mail, invoice, photo), not a purchase: one purchase often has
  several with the same amount. Money totals use the item's own price and are never summed over sources.
- `find_or_merge` and the worker's merge run under `dedupe.WRITE_LOCK`, held until the commit.
- The manual cover search (`covers.search_covers` / `pick_cover` / `upload_cover`) applies no matching rules:
  the owner chooses. A pick downloads only from `covers.COVER_HOSTS`, and every redirect hop must stay on
  those or archive.org; picked and uploaded covers get a versioned file name (`<id>-<time>.<ext>`) so browsers drop the old image.
- Background lookups run on the single enrich worker (`enrich.enrich_in_background`). Parallel lookups
  each hold a database connection and exhaust the pool. The two on-demand endpoints (`POST /{id}/enrich`,
  `/{id}/contents`) run in the request because the caller waits for the result.
- A title a person edits sets `source = "manual"`; the lookup only renames import titles.
- API keys are write-only. `GET /api/settings` masks them; a masked value posted back means "unchanged".
- Schema changes: add an Alembic migration that checks whether the column exists first, so it is
  idempotent. Never edit an applied migration. A failed migration stops the backend from starting.
- Importers that know no platform or type use `dedupe.UNKNOWN_PLATFORM` / `DEFAULT_MEDIA_TYPE`.
  A film or album sent without a platform takes its format from the edition (`dedupe.format_platform`).
  A known platform is stored under one name (`dedupe.canonical_platform`: "Switch" -> "Nintendo Switch"), on
  import and on edit; a new spelling goes in `_PLATFORM_ALIASES` and `_PLATFORM_NAMES`.
- Insights (`routes_analytics.get_insights`): spend is `purchase_price` only; average and median skip free (0) and
  unpriced items; a split shows at most 7 keys (the rest in "Other"), `timeline.keys` equal the split keys so
  colours match. Colours per platform and category come only from `lib/colors.ts`: the cover borders (`MediaCard`) and the charts
  use the same function, so a new platform gets its colour there once.
- UI text is English and Dutch: every visible string comes from `src/i18n/<area>.ts` through `useT(area)` (`lib/i18n.ts`);
  `nl` is typed as `typeof en`, so a missing translation fails `tsc`. Amounts use `formatMoney`, dates `useLocale()`.
  Values from the data (titles, platforms, stores) and backend error messages are not translated. After a save or delete, refetch (`onChanged`); never `window.location.reload()`
  from a detail screen, it drops the user's search, filter and scroll position. A save outside a page
  (Snap) calls `bumpCollection()` from the store; the home and category pages refetch when it changes.
- Files in `uploads/` that no item references and are older than 24 h are removed at startup and after
  every delete (`covers.sweep_uploads`). The 24 h guard covers a Snap photo saved before the user presses Save.
  The sweep does nothing when there are no items, and refuses to delete more than 50 files that are also more than
  half of the folder (a wrong or empty database must not wipe `uploads/`).

## Checks (all must pass before a commit)

```bash
cd backend && uv run --with pytest pytest -q && uvx ruff check . && uvx ruff format --check .
cd frontend && npm test && npx tsc --noEmit -p . && npm run lint && npm run build
```

- Backend tests use in-memory SQLite and mock every external HTTP call (`httpx.MockTransport`); add one per
  new lookup or matching rule.
- Frontend tests (Vitest, `src/**/*.test.ts`) cover pure logic only: sorting, colours, the Insights drill-down.
  Logic that needs a test goes in `src/lib/`, not inside a component.
- `npm run build` needs network (it downloads the Google fonts) and the native Tailwind binary for this
  machine. "Cannot find native binding" from `@tailwindcss/oxide` means `node_modules` was installed elsewhere
  or by an old npm: run `npm ci`, not a manual install. CI skips the build; the Docker image build runs it.
- The backend image runs as uid 1000 (`app`). A bind mount for `/app/data` or `/app/uploads` must be
  writable for that uid; named volumes get it automatically. Start commands use the venv directly
  (`/app/.venv/bin/...`), not `uv run`, which tries to write the venv.
