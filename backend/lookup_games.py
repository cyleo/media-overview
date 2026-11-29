"""Games (IGDB) and Magic: The Gathering cards (Scryfall)."""

import re
import time
from typing import Any, Dict, List, Optional

import httpx

from dedupe import _BRACKET_TAG_RE, normalize_platform, strip_shop_codes
from lookup_http import Keys, NoKey, _request, _unquoted
from lookup_match import _TRAILING_PLATFORM_RE, Hit, _best, _meta, search_title
from models import MediaItem

_igdb_token: Dict[str, Any] = {}

_PUBLISHER_PREFIX_RE = re.compile(
    r"^(?:Nintendo|EA\s+Sports|Sony|Ubisoft|Square\s+Enix|Capcom|Sega|Bandai\s+Namco)\s+",
    re.I,
)


def _igdb_search(client: httpx.Client, query: str, want_platform: Optional[str], keys: Keys) -> List[Dict[str, Any]]:
    body = (
        f'search "{_unquoted(query)}"; fields name,first_release_date,cover.image_id,'
        "platforms.name,platforms.abbreviation,aggregated_rating,total_rating,summary,url; limit 10;"
    )
    r = _request(
        client,
        "POST",
        "https://api.igdb.com/v4/games",
        content=body,
        headers={"Client-ID": keys.igdb_id, "Authorization": f"Bearer {_igdb_token['token']}"},
    )
    r.raise_for_status()
    cands = []
    for g in r.json():
        cover = (g.get("cover") or {}).get("image_id")
        if not cover:
            continue
        if want_platform:
            plats = {normalize_platform(p.get(k)) for p in g.get("platforms") or [] for k in ("name", "abbreviation")}
            if want_platform not in plats:
                continue
        ts = g.get("first_release_date")
        year = time.gmtime(ts).tm_year if ts else None
        raw_rating = g.get("aggregated_rating") or g.get("total_rating")
        cands.append(
            {
                "names": [g["name"]],
                "year": year,
                "url": f"https://images.igdb.com/igdb/image/upload/t_cover_big/{cover}.jpg",
                "rating": round(raw_rating) if raw_rating else None,
                "summary": (g.get("summary") or "").strip() or None,
                "external_url": g.get("url"),
            }
        )
    return cands


def _igdb_auth(client: httpx.Client, keys: Keys) -> None:
    if not (keys.igdb_id and keys.igdb_secret):
        raise NoKey("igdb")
    now = time.time()
    if _igdb_token.get("id") != keys.igdb_id or _igdb_token.get("exp", 0) < now + 60:
        r = _request(
            client,
            "POST",
            "https://id.twitch.tv/oauth2/token",
            params={"client_id": keys.igdb_id, "client_secret": keys.igdb_secret, "grant_type": "client_credentials"},
        )
        r.raise_for_status()
        data = r.json()
        _igdb_token.update(id=keys.igdb_id, token=data["access_token"], exp=now + int(data.get("expires_in", 0)))


def _igdb(client: httpx.Client, item: MediaItem, keys: Keys) -> Optional[Hit]:
    _igdb_auth(client, keys)
    want_platform = normalize_platform(item.platform)
    if want_platform in (None, "physical"):
        want_platform = None
    title = search_title(item)
    # Try the edition-intact title first so remasters with their own IGDB entry (e.g. Metroid Prime Remastered)
    # match directly before falling back to the edition-stripped title or publisher-less title.
    with_edition = " ".join(
        _TRAILING_PLATFORM_RE.sub("", _BRACKET_TAG_RE.sub(" ", strip_shop_codes(item.title))).split()
    )
    no_pub = _PUBLISHER_PREFIX_RE.sub("", title).strip()
    queries = list(dict.fromkeys(q for q in (with_edition, title, no_pub) if q))
    # Without a hit on the item's own platform, the exact same title on any platform still gives the right
    # cover: the platform may be wrong or generic ("Xbox", MGS V Ground Zeroes stored as PS5; 2026-11-28).
    passes = [(want_platform, False)] + ([(None, True)] if want_platform else [])
    for platform, exact_only in passes:
        for q in queries:
            cands = _igdb_search(client, q, platform, keys)
            probe = MediaItem(title=q, year=item.year, media_type=item.media_type)
            # IGDB's first_release_date is the earliest platform's release, not the Switch/PS5 port year.
            # 2026-11-28: IGDB lists "Uncharted 4: A Thief's End", the invoice says "Uncharted 4".
            best = _best(probe, cands, check_year=False, exact_only=exact_only, subtitle_ok=True)
            if best:
                return Hit(best["url"], best["year"], best["names"][0], _meta(best))
    return None


def _scryfall(client: httpx.Client, item: MediaItem, keys: Keys) -> Optional[Hit]:
    """Magic: The Gathering cards by exact name; other collectibles simply get no match."""
    # Shop variant tags "(V.1)" are not part of the card name; a double-faced card is found by its front.
    name = re.sub(r"\s*\(v\.?\s*\d+\)\s*$", "", item.title, flags=re.I).split(" // ")[0].strip()
    r = _request(
        client,
        "GET",
        "https://api.scryfall.com/cards/named",
        params={"exact": name},
        headers={"Accept": "application/json"},
    )
    if r.status_code == 404:
        return None
    r.raise_for_status()
    card = r.json()
    images = card.get("image_uris") or (card.get("card_faces") or [{}])[0].get("image_uris") or {}
    return Hit(images["normal"]) if images.get("normal") else None  # keep the shop title
