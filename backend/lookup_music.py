"""Albums: MusicBrainz release groups with the Cover Art Archive front cover."""

import re
from typing import Any, Dict, List, Optional

import httpx

from dedupe import normalize_title
from lookup_http import Keys, _request, _unquoted
from lookup_match import Hit, _best, search_title
from models import MediaItem

# "Iron Maiden - Powerslave", "Arctic Monkeys: AM": invoices often put the artist before the album.
_ARTIST_ALBUM_RE = re.compile(r"^(?P<artist>[^:–—]+?)(?:\s+[-–—]\s+|\s*:\s+)(?P<album>.+)$")


# Format tags on vinyl/CD invoices are not part of the album name ("Brothers in Arms (2-LP)", "Nirvana (1 LP)").
_MUSIC_FORMAT_RE = re.compile(r"\s*[(\[]\s*(?:\d+\s*[x-]?\s*)?(?:lp|cd|vinyl)s?\s*[)\]]", re.I)


def _musicbrainz(client: httpx.Client, item: MediaItem, keys: Keys) -> Optional[Hit]:
    title = _MUSIC_FORMAT_RE.sub("", search_title(item)).strip() or search_title(item)
    found = _musicbrainz_album(client, item, title, item.creator)
    split = _ARTIST_ALBUM_RE.match(title)
    # The head is the artist when no creator is known, or when it is the known creator ("Bloc Party - Silent Alarm").
    if not found and split and (not item.creator or normalize_title(split["artist"]) == normalize_title(item.creator)):
        artist, album = (item.creator or split["artist"]).strip(), split["album"].strip()
        probe = MediaItem(title=album, year=item.year, media_type=item.media_type, creator=artist)
        found = _musicbrainz_album(client, probe, album, artist)
    return found


def _musicbrainz_album(client: httpx.Client, item: MediaItem, title: str, creator: Optional[str]) -> Optional[Hit]:
    title = _unquoted(title)  # the same title the search sends, for _best
    cands = _musicbrainz_search(client, title, creator)
    matches = [c for c in cands if _best(item, [c], title=title)]
    # Title alone, several different artists -> ambiguous, better no cover than a wrong one.
    if not item.creator and len({c["creator"] for c in matches if c.get("creator")}) > 1:
        return None
    for c in matches:  # a release group may have no front cover
        if _request(client, "HEAD", c["url"]).status_code == 200:
            return Hit(c["url"], c["year"], meta={"creator": c.get("creator") or None})
    return None


def _musicbrainz_search(
    client: httpx.Client, title: str, creator: Optional[str], min_score: int = 90
) -> List[Dict[str, Any]]:
    query = f'releasegroup:"{_unquoted(title)}"'
    if creator:
        query += f' AND artist:"{_unquoted(creator)}"'
    r = _request(
        client,
        "GET",
        "https://musicbrainz.org/ws/2/release-group/",
        params={"query": query, "fmt": "json", "limit": 8},
    )
    r.raise_for_status()
    cands = []
    for rg in r.json().get("release-groups", []):
        if int(rg.get("score", 0)) < min_score:
            continue
        credit = [a for a in rg.get("artist-credit", []) if isinstance(a, dict)]
        artist = "".join(a.get("name", "") + a.get("joinphrase", "") for a in credit).strip()
        date = rg.get("first-release-date") or ""
        cands.append(
            {
                "names": [rg["title"], f"{artist} {rg['title']}", f"{rg['title']} {artist}"],
                "year": int(date[:4]) if date[:4].isdigit() else None,
                "url": f"https://coverartarchive.org/release-group/{rg['id']}/front-500",
                "creator": artist,
                "external_url": f"https://musicbrainz.org/release-group/{rg['id']}",
            }
        )
    return cands
