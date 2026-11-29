"""Matching shared by the lookups: the search title of an item, the candidate picker, the lookup result."""

import re
from typing import Any, Dict, List, NamedTuple, Optional

from dedupe import (
    _BRACKET_TAG_RE,
    _EDITION_SUFFIX_RE,
    _creators_conflict,
    normalize_title,
    strip_shop_codes,
    titles_match,
)
from models import MediaItem

# Shop-invoice noise: a leading platform SKU code and a trailing region tag
# ("NSW2 ZELDA OCARINA OF TIME NL", MediaMarkt) -> IGDB finds nothing with them.
_TRAILING_PLATFORM_RE = re.compile(r"(?:[\s:\-]+)\b(?:Nintendo\s+Switch\s*2?|PlayStation\s*[345])\s*$", re.I)


def search_title(item: MediaItem) -> str:
    """Title without platform tag, edition suffix, or shop codes ("Marvel's Wolverine PS5" -> "Marvel's Wolverine")."""
    title = strip_shop_codes(item.title)
    title = _BRACKET_TAG_RE.sub(" ", title)
    title = _TRAILING_PLATFORM_RE.sub("", title)
    plat = (item.platform or "").strip()
    if plat and title.lower().endswith(" " + plat.lower()):
        title = title[: -len(plat)].rstrip(" -:(")
    for _ in range(2):
        updated = _EDITION_SUFFIX_RE.sub("", title).strip(" :-–—")
        if updated == title:
            break
        title = updated
    return " ".join(title.split()) or item.title


class Hit(NamedTuple):
    cover: str  # image URL to download
    year: Optional[int] = None
    name: Optional[str] = None  # canonical title; None keeps the item's own
    meta: Optional[Dict[str, Any]] = None  # rating, summary, external_url, creator, contents


def _best(
    item: MediaItem,
    cands: List[Dict[str, Any]],
    *,
    check_year: bool = True,
    title: Optional[str] = None,
    unique_creator: bool = False,
    exact_only: bool = False,
    subtitle_ok: bool = False,
) -> Optional[Dict[str, Any]]:
    """Pick the first candidate with an exact normalized title, else the first fuzzy match.
    Each cand: {"names": [..], "year": int|None, ...}. Year differs by >1 -> reject (unless check_year=False).
    title: match on this instead of the cleaned item title (book queries are cleaned per source).
    unique_creator: without a known creator, refuse a pool with several creators (same-titled books).
    exact_only: ignore fuzzy matches (used when a weaker filter, such as another platform, found the candidates).
    subtitle_ok: a title ending in a sequel number also takes "<title>: Subtitle" when no candidate is exact
    ("Uncharted 4" -> "Uncharted 4: A Thief's End"); an exact "Halo 3" still beats "Halo 3: ODST"."""
    if title is None:
        title = search_title(item)
    want = normalize_title(title)
    exact, fuzzy, subtitled = [], [], []
    for c in cands:
        if check_year and item.year and c.get("year") and abs(item.year - c["year"]) > 1:
            continue
        if _creators_conflict(item.creator, c.get("creator")):
            continue
        if any(normalize_title(n) == want for n in c["names"]):
            exact.append(c)
        elif not exact_only and subtitle_ok and re.search(r"\s\d+$", want) and _is_subtitled(want, c["names"]):
            subtitled.append(c)
        elif not exact_only and any(titles_match(title, n) for n in c["names"]):
            fuzzy.append(c)
    pool = exact or subtitled or fuzzy
    if not pool:
        return None
    if unique_creator and not item.creator:
        if len({normalize_title(c["creator"]) for c in pool if c.get("creator")}) > 1:
            return None
    return pool[0]


def _is_subtitled(want: str, names: List[str]) -> bool:
    """True for "<want>: Something" (a colon after the whole wanted title)."""
    return any(":" in n and normalize_title(n.split(":", 1)[0]) == want for n in names)


def _meta(best: Dict[str, Any]) -> Dict[str, Any]:
    return {k: best.get(k) for k in ("rating", "summary", "external_url")}


def _score(avg: Optional[float], scale: int, votes: Optional[int] = None) -> Optional[int]:
    """0-100 from an average rating: scale 10 for a 0-10 average, 20 for 0-5. With votes (TMDB), fewer than 10
    votes give no score."""
    if not avg or (votes is not None and votes < 10):
        return None
    return round(avg * scale)
