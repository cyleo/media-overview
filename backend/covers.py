"""Cover files: download (allowlisted redirects, size limit), store and apply; the manual cover search, pick
and upload; the sweep of unreferenced uploads."""

import os
import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

import httpx
from sqlmodel import Session, select

from dedupe import normalize_title
from lookup_books import _apple_books_search, _openlibrary_search
from lookup_games import _igdb_auth, _igdb_search, _scryfall
from lookup_http import Keys, _client_for, _request, logger
from lookup_music import _musicbrainz_search
from lookup_tmdb import _tmdb_search
from models import AppSettings, ItemSource, MediaItem

UPLOAD_DIR = "uploads"
COVER_PREFIX = "/uploads/covers/"
MAX_COVER_BYTES = 8 * 1024 * 1024
MAX_HOPS = 9  # a cover download follows at most 8 redirects


def _download(
    client: httpx.Client,
    url: str,
    item_id: uuid.UUID,
    name: Optional[str] = None,
    *,
    allowed: Optional[Callable[[str], bool]] = None,
) -> str:
    """Fetch an image into uploads/covers. Redirects are followed by hand so `allowed` can veto every hop, and
    the body is read in chunks so an oversized file stops at the limit instead of filling memory (2026-11-28)."""
    for _ in range(MAX_HOPS):
        if allowed and not allowed(url):
            raise ValueError("The image redirects outside the allowed cover hosts.")
        r = _request(client, "GET", url, stream=True, follow_redirects=False)
        try:
            if r.is_redirect:
                url = str(r.url.join(r.headers["location"]))
                continue
            r.raise_for_status()
            if not r.headers.get("content-type", "").startswith("image/"):
                raise ValueError("not a usable image")
            data = bytearray()
            for chunk in r.iter_bytes():
                data += chunk
                if len(data) > MAX_COVER_BYTES:
                    raise ValueError("not a usable image")
            if not data:
                raise ValueError("not a usable image")
            return _store_cover(bytes(data), name or f"{item_id}.jpg")
        finally:
            r.close()
    raise ValueError("too many redirects")


def _store_cover(data: bytes, name: str) -> str:
    os.makedirs(os.path.join(UPLOAD_DIR, "covers"), exist_ok=True)
    with open(os.path.join(UPLOAD_DIR, "covers", name), "wb") as f:
        f.write(data)
    return f"{COVER_PREFIX}{name}"


def _apply_cover(session: Session, item: MediaItem, new_url: str) -> None:
    """Make new_url the main image; an own photo it replaces stays visible as a source image."""
    old = item.image_url
    if old and not old.startswith(COVER_PREFIX):  # a stock cover is not an own photo
        src = session.exec(select(ItemSource).where(ItemSource.item_id == item.id)).all()
        if not any(s.image_url == old for s in src) and src:
            first = next((s for s in src if not s.image_url), src[0])
            first.image_url = first.image_url or old
            session.add(first)
    item.image_url = new_url
    session.add(item)


# --- manual cover search -----------------------------------------------------------------
# For titles the automatic lookup cannot match: the owner types a query, picks a cover from
# the candidates, or uploads an own image. Every pick is the owner's choice, so no matching rules.

SEARCH_LIMIT = 12
# Hosts the candidates come from; a pick from anywhere else is refused (the backend fetches the URL).
COVER_HOSTS = (
    "images.igdb.com",
    "image.tmdb.org",
    "covers.openlibrary.org",
    "coverartarchive.org",
    ".mzstatic.com",
    "cards.scryfall.io",
    "cover.biblion.nl",
)


def _candidate(c: Dict[str, Any], source: str) -> Dict[str, Any]:
    return {
        "title": c["names"][0],
        "year": c.get("year"),
        "creator": c.get("creator"),
        "image_url": c["url"],
        "external_url": c.get("external_url"),
        "rating": c.get("rating"),
        "summary": c.get("summary"),
        "source": source,
    }


def search_covers(
    session: Session, item: MediaItem, query: str, client: Optional[httpx.Client] = None
) -> List[Dict[str, Any]]:
    """Cover candidates for a free-text query in the item's media type, on any platform. Raises NoKey."""
    keys = Keys(session.get(AppSettings, 1))
    query = " ".join(query.split())[:200]
    found: List[Dict[str, Any]] = []
    with _client_for(client) as client:
        if item.media_type == "Games":
            _igdb_auth(client, keys)
            found = [_candidate(c, "IGDB") for c in _igdb_search(client, query, None, keys)]
        elif item.media_type == "Movies":
            found = [_candidate(c, "TMDB") for c in _tmdb_search(client, query, keys)]
        elif item.media_type == "Books":
            # Dutch cookbooks and travel guides are often only in Apple Books.
            found = [_candidate(c, "Open Library") for c in _openlibrary_search(client, query, None)]
            for country in ("nl", "gb"):
                found += [_candidate(c, "Apple Books") for c in _apple_books_search(client, query, country)]
        elif item.media_type == "Music":
            found = [_candidate(c, "MusicBrainz") for c in _musicbrainz_search(client, query, None, min_score=50)]
        elif item.media_type == "Collectibles":
            hit = _scryfall(client, MediaItem(title=query, media_type="Collectibles"), keys)
            if hit:
                found = [{**_candidate({"names": [query], "url": hit.cover}, "Scryfall")}]
    unique = list({c["image_url"]: c for c in found}.values())
    return unique[:SEARCH_LIMIT]


def _host_allowed(url: str, hosts: tuple) -> bool:
    try:
        u = httpx.URL(url)
    except Exception:
        return False
    host = u.host or ""
    return u.scheme == "https" and any(host == h or (h.startswith(".") and host.endswith(h)) for h in hosts)


def _allowed_cover_url(url: str) -> bool:
    return _host_allowed(url, COVER_HOSTS)


# A pick may redirect (Cover Art Archive and Open Library hand out archive.org storage hosts), nowhere else.
REDIRECT_HOSTS = COVER_HOSTS + ("archive.org", ".archive.org")


def _allowed_redirect_url(url: str) -> bool:
    return _host_allowed(url, REDIRECT_HOSTS)


# A picked or uploaded cover; enrich.owner_chose uses it to leave such items alone.
_VERSIONED_COVER_RE = re.compile(re.escape(COVER_PREFIX) + r"[0-9a-fA-F-]{36}-\d+\.\w+$")


def _versioned_name(item_id: uuid.UUID, ext: str) -> str:
    # A new file name, so browsers and the image optimizer do not keep showing the old cover.
    return f"{item_id}-{int(time.time())}.{ext}"


def pick_cover(
    session: Session, item: MediaItem, choice: Dict[str, Any], client: Optional[httpx.Client] = None
) -> MediaItem:
    """Use a candidate from search_covers. With use_title, its title becomes the item's (source manual)."""
    url = choice.get("image_url") or ""
    if not _allowed_cover_url(url):
        raise ValueError("This image does not come from a cover search.")
    with _client_for(client) as client:
        new_url = _download(client, url, item.id, _versioned_name(item.id, "jpg"), allowed=_allowed_redirect_url)
    title = (choice.get("title") or "").strip()
    if choice.get("use_title") and title and title != item.title:
        item.title, item.normalized_title, item.source = title, normalize_title(title), "manual"
    if choice.get("year") and item.year is None:
        item.year = choice["year"]
    if choice.get("creator") and not item.creator:
        item.creator = choice["creator"]
    # The details describe the chosen work, so they replace what a wrong automatic match left.
    for key in ("external_url", "summary", "rating"):
        if choice.get(key) is not None:
            setattr(item, key, choice[key])
    _apply_cover(session, item, new_url)
    session.commit()
    session.refresh(item)
    sweep_uploads(session)
    return item


def upload_cover(session: Session, item: MediaItem, data: bytes, ext: str) -> MediaItem:
    """An own image as the cover (a cookbook no database knows)."""
    if not (0 < len(data) <= MAX_COVER_BYTES):
        raise ValueError("The image is empty or larger than 8 MB.")
    _apply_cover(session, item, _store_cover(data, _versioned_name(item.id, ext)))
    session.commit()
    session.refresh(item)
    sweep_uploads(session)
    return item


def sweep_uploads(session: Session) -> int:
    """Delete photos and covers in uploads/ that no item points to. Returns how many went."""
    # An empty table means a fresh or wrong database (DATABASE_URL missing), not an empty collection: with
    # nothing referenced the startup sweep deleted every upload older than 24 h (2026-11-28).
    if session.exec(select(MediaItem.id).limit(1)).first() is None:
        return 0
    used = set(session.exec(select(MediaItem.image_url).where(MediaItem.image_url.is_not(None))).all())
    # An own photo that a stock cover replaced lives on its ItemSource and must stay.
    used |= set(session.exec(select(ItemSource.image_url).where(ItemSource.image_url.is_not(None))).all())
    cutoff = time.time() - 24 * 3600  # Snap saves the photo before the user presses Save
    present = 0
    stale: List[str] = []
    for sub, prefix in (("", "/uploads/"), ("covers", COVER_PREFIX)):
        try:
            entries = list(os.scandir(os.path.join(UPLOAD_DIR, sub)))
        except OSError:
            continue
        for e in entries:
            try:
                if not e.is_file(follow_symlinks=False):
                    continue
                present += 1
                if prefix + e.name not in used and e.stat().st_mtime < cutoff:
                    stale.append(e.path)
            except OSError:
                pass
    # A database that lost most references (wrong or restored DB) would otherwise take the files with it.
    if len(stale) > 50 and len(stale) * 2 > present:
        logger.warning("sweep_uploads: refused to delete %d of %d files, check DATABASE_URL", len(stale), present)
        return 0
    removed = 0
    for path in stale:
        try:
            os.remove(path)
            removed += 1
        except OSError:
            pass
    if removed:
        logger.info("sweep_uploads: removed %d unreferenced files", removed)
    return removed
