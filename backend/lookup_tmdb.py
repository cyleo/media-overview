"""Films and series (TMDB): movies, TV seasons, and box sets as TMDB collections with their film list."""

import re
import time
import uuid
from typing import Any, Dict, List, Optional

import httpx
from sqlmodel import Session

from dedupe import normalize_title
from lookup_http import Keys, NoKey, _client_for, _request
from lookup_match import Hit, _best, _meta, _score, search_title
from models import AppSettings, MediaItem

_BOXSET = re.compile(
    r"\b(collection|collectie|verzameling|trilogy|trilogie|quadrilogy|box\s*set|boxset|complete|compleet"
    r"|saga|anthology|\d+[- ](?:films?|movies?))\b",
    re.I,
)
# Anniversary wording around a series name ("James Bond 50 jaar", "Bond 50: Celebrating Five Decades").
# A bare number is a sequel number ("Fantastic 4 Collection"), except behind a colon (_ANNIVERSARY_NUMBER).
_ANNIVERSARY = re.compile(r"\b(\d+\s*(jaar|years?)|anniversary|jubileum|celebrating.*)\b", re.I)
_ANNIVERSARY_NUMBER = re.compile(r"\s+\d{2,}$")
_SEASON_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_SEASON_RE = re.compile(
    r"[\s:\-]+(?:season|series|seizoen|staffel)\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b.*$",
    re.I,
)


def _parse_season(title: str) -> Optional[tuple[str, int]]:
    m = _SEASON_RE.search(title)
    if not m:
        return None
    raw = m.group(1).lower()
    num = int(raw) if raw.isdigit() else _SEASON_WORDS.get(raw)
    base = title[: m.start()].strip(" :-")
    return (base, num) if base and num else None


# Numbered parts or a year span ending a box-set title: "Toy Story 1, 2 and 3", "Iron Man 1-3", "007: 1979-2002"
# (2026-11-28: the first was not seen as a box, the last lost its series name and listed all 25 Bond films).
_YEAR_SPAN = re.compile(r"[\s:]+((?:19|20)\d{2})\s*[-–]\s*((?:19|20)\d{2})\s*$")
_PART_LIST = re.compile(r"[\s:]+(\d{1,2}(?:\s*(?:,|-|–|&|\band\b|\ben\b)\s*\d{1,2})+)\s*$", re.I)
_ROMAN_SPAN = re.compile(r"[\s:]+[IVX]{1,4}\s*[-–]\s*[IVX]{1,4}\s*$")  # "Rocky I-VI"; upper case only
_VOLUME_TAIL = re.compile(r"[\s,]+(?:vol(?:ume)?s?\.?|deel|part)$", re.I)  # "Kill Bill Vol. 1 & 2"
_SERIES_ALIAS = {"007": "James Bond"}


def collection_base(title: str) -> Optional[str]:
    """Series name of a box set ("Harry Potter: The Complete 8-Film Collection" -> "Harry Potter"), else None."""
    span = _YEAR_SPAN.search(title) or _PART_LIST.search(title) or _ROMAN_SPAN.search(title)
    if span:
        base = title[: span.start()].strip(" :-")
        # "The Godfather Trilogy 1972-1990", "Kill Bill Vol. 1 & 2": drop the box and volume words (2026-11-28)
        base = " ".join(_VOLUME_TAIL.sub("", _BOXSET.sub(" ", base)).split()).strip(" :-") or base
        return _SERIES_ALIAS.get(base.lower(), base) or None
    if not _BOXSET.search(title):
        return None
    # "&" splits a double feature of one series ("Sherlock Holmes & Sherlock Holmes: A Game of Shadows"),
    # not a name such as "Fast & Furious".
    left, amp, right = title.partition("&")
    if amp and left.strip() and right.strip().lower().startswith(left.strip().lower()):
        title = left.strip()
    head, sep, tail = title.partition(":")
    # The colon ends the series name only before box wording ("Bond 50: The Complete ..."), not inside it
    # ("Mission: Impossible 6-Movie Collection").
    lead = tail.strip()
    boxed = (
        sep and head.strip() and _BOXSET.search(tail) and (_BOXSET.match(lead) or re.match(r"(?:the\b|\d)", lead, re.I))
    )
    if boxed:
        base = _ANNIVERSARY_NUMBER.sub("", head)
    else:
        base = _BOXSET.sub(" ", title)
    base = " ".join(_ANNIVERSARY.sub(" ", base).replace("-", " ").split()).strip(" :")
    # "The Complete Toy Story Collection" -> "The Toy Story" -> "Toy Story"
    if re.search(r"\bthe\s+(?:complete|compleet)\b", title, re.I) and base.lower().startswith("the "):
        base = base[4:].strip()
    return base or None


def _tmdb_auth(keys: Keys):
    if not keys.tmdb:
        raise NoKey("tmdb")
    if len(keys.tmdb) > 40:  # v4 read access token
        return {}, {"Authorization": f"Bearer {keys.tmdb}"}
    return {"api_key": keys.tmdb}, {}


def _tmdb_tv_season(client: httpx.Client, series_title: str, season_num: int, keys: Keys) -> Optional[Hit]:
    auth, headers = _tmdb_auth(keys)
    r = _request(
        client,
        "GET",
        "https://api.themoviedb.org/3/search/tv",
        params={**auth, "query": series_title, "include_adult": "false"},
        headers=headers,
    )
    r.raise_for_status()
    cands = [
        {
            "id": m["id"],
            "names": [n for n in (m.get("name"), m.get("original_name")) if n],
            "poster_path": m.get("poster_path"),
            "rating": _score(m.get("vote_average"), 10, m.get("vote_count", 0)),
            "summary": (m.get("overview") or "").strip() or None,
        }
        for m in r.json().get("results", [])
        if m.get("id") and (m.get("name") or m.get("original_name"))
    ]
    best = _best(MediaItem(title=series_title, media_type="Movies"), cands, check_year=False)
    if not best:
        return None
    sr = _request(
        client,
        "GET",
        f"https://api.themoviedb.org/3/tv/{best['id']}/season/{season_num}",
        params=auth,
        headers=headers,
    )
    sdata = sr.json() if sr.status_code == 200 else {}
    poster = sdata.get("poster_path") or best.get("poster_path")
    if not poster:
        return None
    meta = {
        "rating": best.get("rating"),
        "summary": (sdata.get("overview") or "").strip() or best.get("summary"),
        "external_url": f"https://www.themoviedb.org/tv/{best['id']}/season/{season_num}",
    }
    return Hit(f"https://image.tmdb.org/t/p/w500{poster}", meta=meta)


def _tmdb(client: httpx.Client, item: MediaItem, keys: Keys) -> Optional[Hit]:
    season = _parse_season(search_title(item))
    if season:
        hit = _tmdb_tv_season(client, season[0], season[1], keys)
        if hit:
            return hit
    cands = _tmdb_search(client, search_title(item), keys)
    best = _best(item, cands)
    if best:
        return Hit(best["url"], best["year"], best["names"][0], _meta(best))
    coll = _find_collection(client, item, keys)
    if not coll or not coll.get("poster_path"):
        return None
    meta = {"external_url": f"https://www.themoviedb.org/collection/{coll['id']}"}
    if not item.contents:  # new box set: list its films; the owner unchecks what the box lacks
        # Handed back in meta, not written here: a failed cover download left it dirty in the shared
        # session and the next commit saved a list without a cover (2026-11-28).
        meta["contents"] = box_films(_collection_films(client, coll["id"], keys), search_title(item))
    return Hit(f"https://image.tmdb.org/t/p/w500{coll['poster_path']}", meta=meta)  # keep the box-set title


def _tmdb_search(client: httpx.Client, query: str, keys: Keys) -> List[Dict[str, Any]]:
    auth, headers = _tmdb_auth(keys)
    params: Dict[str, Any] = {**auth, "query": query, "include_adult": "false"}
    r = _request(client, "GET", "https://api.themoviedb.org/3/search/multi", params=params, headers=headers)
    r.raise_for_status()
    cands = []
    for m in r.json().get("results", []):
        if m.get("media_type") not in ("movie", "tv") or not m.get("poster_path"):
            continue
        date = m.get("release_date") or m.get("first_air_date") or ""
        cands.append(
            {
                "names": [
                    n for n in (m.get("title"), m.get("name"), m.get("original_title"), m.get("original_name")) if n
                ],
                "year": int(date[:4]) if date[:4].isdigit() else None,
                "url": f"https://image.tmdb.org/t/p/w500{m['poster_path']}",
                "rating": _score(m.get("vote_average"), 10, m.get("vote_count", 0)),
                "summary": (m.get("overview") or "").strip() or None,
                "external_url": f"https://www.themoviedb.org/{m['media_type']}/{m['id']}" if m.get("id") else None,
                "votes": m.get("vote_count") or 0,
            }
        )
    # Same-named titles: the most voted first, so "The Avengers" without a year is the 2012 film, not the 1961 series.
    cands.sort(key=lambda c: -c["votes"])
    return cands


def _find_collection(client: httpx.Client, item: MediaItem, keys: Keys) -> Optional[Dict[str, Any]]:
    """Box sets have no movie entry; TMDB lists them as a collection ("Harry Potter Collection")."""
    base = collection_base(search_title(item))
    if not base:
        return None
    auth, headers = _tmdb_auth(keys)
    r = _request(
        client, "GET", "https://api.themoviedb.org/3/search/collection", params={**auth, "query": base}, headers=headers
    )
    r.raise_for_status()
    want = normalize_title(base)
    results = r.json().get("results", [])
    names = [normalize_title(re.sub(r"\s*collection$", "", c.get("name") or "", flags=re.I)) for c in results]
    # Exact series name first ("Lord of the Rings", not "(Animated)");
    # else one that contains it ("Bond" -> "James Bond").
    for c, name in zip(results, names, strict=True):
        if name == want:
            return c
    for c, name in zip(results, names, strict=True):
        if set(want.split()) <= set(name.split()) and "animated" not in name:
            return c
    return None


def _collection_films(client: httpx.Client, collection_id: int, keys: Keys) -> List[Dict[str, Any]]:
    """Released films of a TMDB collection, oldest first, all marked owned."""
    auth, headers = _tmdb_auth(keys)
    r = _request(
        client, "GET", f"https://api.themoviedb.org/3/collection/{collection_id}", params=auth, headers=headers
    )
    r.raise_for_status()
    today = time.strftime("%Y-%m-%d")
    parts = [p for p in r.json().get("parts", []) if p.get("title") and "" < (p.get("release_date") or "") <= today]
    parts.sort(key=lambda p: p["release_date"])
    return [{"title": p["title"], "year": int(p["release_date"][:4]), "owned": True} for p in parts]


def box_films(films: List[Dict[str, Any]], title: str) -> List[Dict[str, Any]]:
    """The films a dated or numbered box names ("1979-2002", "1, 2 and 3"); all of them when it names none."""
    if m := _YEAR_SPAN.search(title):
        keep = [f for f in films if int(m[1]) <= f["year"] <= int(m[2])]
    elif m := _PART_LIST.search(title):
        nums = [int(n) for n in re.findall(r"\d+", m[1])]
        span = len(nums) == 2 and re.search(r"[-–]", m[1])
        wanted = set(range(nums[0], nums[1] + 1)) if span else set(nums)
        # Release positions are only the part numbers when the box starts at part 1: "Star Wars 4-6" are the
        # original trilogy, which TMDB lists at positions 4-6 (the prequels) by release date (2026-11-28).
        keep = [f for i, f in enumerate(films, 1) if i in wanted] if 1 in wanted else films
    else:
        return films
    return keep or films


def fill_contents(session: Session, item_id: uuid.UUID, client: Optional[httpx.Client] = None) -> Optional[MediaItem]:
    """(Re)fill a box set's film list from TMDB, also when it already has a cover. None if no collection fits."""
    item = session.get(MediaItem, item_id)
    if not item:
        return None
    keys = Keys(session.get(AppSettings, 1))
    with _client_for(client) as client:
        coll = _find_collection(client, item, keys)
        if not coll:
            return None
        item.contents = box_films(_collection_films(client, coll["id"], keys), search_title(item))
    session.add(item)
    session.commit()
    session.refresh(item)
    return item
