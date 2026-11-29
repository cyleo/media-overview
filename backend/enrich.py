"""Automatic stock covers.

Looks up a cover per media_type (Games: IGDB, Movies: TMDB, Books: Open Library,
Music: MusicBrainz + Cover Art Archive), downloads it to uploads/covers/<item_id>.jpg
and makes it the main image. An own snap photo stays on its ItemSource.
Imported items (shop invoice names) also get the matched canonical title.

A missing API key skips that source (logged once); enrichment never raises.
This module decides what an item needs and runs the single background worker; the lookups live in
lookup_*.py (HTTP plumbing in lookup_http), cover files and the manual cover search in covers.py.
"""

import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Optional

import httpx
from sqlmodel import Session, select

# "X as X" imports are re-exports for the tests, which call them through enrich. Settings the tests patch
# (UPLOAD_DIR, MAX_COVER_BYTES, MIN_INTERVAL, new_client, _warned, _igdb_token) are not re-exported on purpose:
# a patch must land in the module that reads them.
import lookup_http
from covers import _VERSIONED_COVER_RE, COVER_PREFIX, _apply_cover, _download
from covers import pick_cover as pick_cover
from covers import search_covers as search_covers
from covers import sweep_uploads as sweep_uploads
from dedupe import WRITE_LOCK, merge_into_existing, normalize_title
from lookup_books import _openlibrary
from lookup_games import _igdb, _scryfall
from lookup_http import USER_AGENT as USER_AGENT
from lookup_http import Keys, NoKey, _client_for, _warn_once, logger
from lookup_match import search_title
from lookup_music import _musicbrainz
from lookup_tmdb import _tmdb
from lookup_tmdb import box_films as box_films
from lookup_tmdb import collection_base as collection_base
from lookup_tmdb import fill_contents as fill_contents
from models import AppSettings, MediaItem


def needs_cover(item: MediaItem) -> bool:
    return not (item.image_url or "").startswith(COVER_PREFIX)


# Titles from these sources are copied from a shop invoice; manual/snap titles were checked by a person.
IMPORT_SOURCES = {"paperless", "sheets", "gemini"}


def needs_name(item: MediaItem) -> bool:
    """Invoice title still raw: shop codes/platform tag present, or ALL CAPS while no cover was fetched yet."""
    if item.source not in IMPORT_SOURCES or item.media_type == "Music":  # album names lack the artist
        return False
    title = item.title.strip()
    return search_title(item) != title or (title.isupper() and needs_cover(item))


def owner_chose(item: MediaItem) -> bool:
    """A cover the owner picked or uploaded (versioned file name, see _versioned_name): the refresh must not put
    another work's score and synopsis on it (2026-11-28). Not source "manual": that is also every UI-made item."""
    return bool(_VERSIONED_COVER_RE.match(item.image_url or ""))


def needs_meta(item: MediaItem) -> bool:
    """Score, synopsis or info link still missing, for the types whose lookups provide them."""
    return (
        item.media_type in ("Games", "Movies", "Books")
        and not owner_chose(item)
        and (item.rating is None or not item.summary or not item.external_url)
    )


def needs_enrich(item: MediaItem, *, refresh_meta: bool = False) -> bool:
    return needs_cover(item) or needs_name(item) or (refresh_meta and needs_meta(item))


LOOKUPS = {"Games": _igdb, "Movies": _tmdb, "Books": _openlibrary, "Music": _musicbrainz, "Collectibles": _scryfall}


def _apply_meta(item: MediaItem, meta: Dict[str, Any]) -> None:
    """Fill what the item still lacks from a lookup's meta; a value already set is kept."""
    # creator: MusicBrainz, the artist of the matched album; contents: the films of a TMDB box set
    for key in ("contents", "summary", "external_url", "creator"):
        if meta.get(key) and not getattr(item, key):
            setattr(item, key, meta[key])
    if meta.get("rating") is not None and item.rating is None:
        item.rating = meta["rating"]


def _rename_and_merge(session: Session, item: MediaItem, name: str, new_url: Optional[str]) -> Optional[MediaItem]:
    """Give the item its canonical name; when another item already has it, merge into that one and commit.
    Returns the item merged into, or None (the rename is then left uncommitted)."""
    logger.info("enrich: title %r -> %r", item.title, name)
    item_id = item.id
    item.title, item.normalized_title = name, normalize_title(name)
    # Hold the write lock until the commit: a webhook item arriving in between could otherwise be
    # attached to the item this merge is about to delete.
    with WRITE_LOCK:
        target = merge_into_existing(session, item)
        if target:
            if new_url and not target.image_url:
                target.image_url = new_url
            session.commit()
            logger.info("enrich: merged %s into %s (%s)", item_id, target.id, target.title)
    return target


def enrich_item(
    session: Session,
    item_id: uuid.UUID,
    client: Optional[httpx.Client] = None,
    *,
    refresh_meta: bool = False,
) -> Dict[str, Any]:
    """Returns {"status": cover_set|renamed|has_cover|no_match|skipped_no_key|unsupported|error}."""
    item = session.get(MediaItem, item_id)
    if not item:
        return {"status": "not_found"}
    want_cover, want_name = needs_cover(item), needs_name(item)
    want_meta = refresh_meta and needs_meta(item)
    if not (want_cover or want_name or want_meta):
        return {"status": "has_cover", "image_url": item.image_url}
    lookup = LOOKUPS.get(item.media_type or "")
    if not lookup:
        return {"status": "unsupported"}
    keys = Keys(session.get(AppSettings, 1))
    with _client_for(client) as client:
        try:
            found = lookup(client, item, keys)
            if not found:
                # Logged so a miss is visible in docker logs instead of a silently missing cover.
                logger.info("enrich: no match for %r (%s, %s)", item.title, item.media_type, item.platform)
                return {"status": "no_match"}
            year, name, meta = found.year, found.name, found.meta or {}
            new_url = _download(client, found.cover, item.id) if want_cover else None
        except NoKey as exc:
            _warn_once(
                f"nokey:{exc}", f"enrich: no API key for {exc}, source skipped (set it under Settings > Cover lookup)"
            )
            return {"status": "skipped_no_key", "source": str(exc)}
        except Exception as exc:  # network/API trouble must never fail the item
            logger.warning("enrich %s failed: %s: %s", item_id, type(exc).__name__, exc)
            return {"status": "error", "detail": type(exc).__name__}

    try:
        _apply_meta(item, meta)
        if want_name and name and name != item.title:
            target = _rename_and_merge(session, item, name, new_url)
            if target:
                return {"status": "merged", "into": str(target.id), "title": target.title}
        if year and item.year is None:
            item.year = year
        if not new_url:
            session.add(item)
            session.commit()
            return {"status": "renamed" if want_name and item.title == name else "has_cover", "title": item.title}

        _apply_cover(session, item, new_url)
        session.commit()
        logger.info("enrich: cover set for %s (%s)", item.title, item.media_type)
        return {"status": "cover_set", "image_url": new_url, "title": item.title}
    except Exception as exc:  # the item may be gone or merged meanwhile (StaleDataError): skip it, keep the batch
        session.rollback()
        logger.warning("enrich %s failed while saving: %s: %s", item_id, type(exc).__name__, exc)
        return {"status": "error", "detail": type(exc).__name__}


def _session() -> Session:
    from database import engine

    return Session(engine)


# One worker for all background enrichment. A run holds a DB connection while it waits on
# the (per-host throttled) network, so parallel runs only exhausted the pool: saving a
# 20-item shelf snap made the remaining saves time out with QueuePool errors (2026-11-24).
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="enrich")


def _logged(fn, *args) -> None:
    try:
        fn(*args)
    except Exception:  # a future swallows exceptions; keep them in docker logs
        logger.exception("background enrich failed")


def enrich_in_background(item_id: uuid.UUID) -> None:
    _worker.submit(_logged, _enrich_one, item_id)


def enrich_missing_in_background(*, refresh_meta: bool = False) -> None:
    _worker.submit(_logged, _enrich_all, refresh_meta)


def _enrich_one(item_id: uuid.UUID) -> None:
    with _session() as session:
        enrich_item(session, item_id)


def _enrich_all(refresh_meta: bool = False) -> None:
    with _session() as session, lookup_http.new_client() as client:
        ids = [i.id for i in session.exec(select(MediaItem)).all() if needs_enrich(i, refresh_meta=refresh_meta)]
        counts: Dict[str, int] = {}
        for item_id in ids:
            try:
                res = enrich_item(session, item_id, client, refresh_meta=refresh_meta)["status"]
            except Exception:  # one bad item must not end the backfill (2026-11-28)
                session.rollback()
                logger.exception("enrich %s failed", item_id)
                res = "error"
            counts[res] = counts.get(res, 0) + 1
    logger.info("enrich backfill done: %s", counts)
