"""Deduplication, normalization, and fuzzy title matching for Media Overview.

Matching strategy & rationale:
1. `external_ref` (exact, unique): guarantees idempotency for Paperless backfill/webhooks
   and prevents duplicate ItemSource rows even if `force=True`.
2. `barcode` (exact trimmed): physical EAN/UPC/ISBN match across any source.
3. Normalized + fuzzy title with matching `(media_type, platform)`:
   - Title normalization strips accents, lowercases, removes edition/platform tags
     (e.g. "Deluxe Edition", "Collector's Edition", "(Switch)"), and strips punctuation.
   - `titles_match()` combines:
     a) Exact normalized match;
     b) Sequel/number guard (prevents "Spider-Man" matching "Spider-Man 2" or
        "Mario Kart 7" matching "Mario Kart 8", while preserving digits inside acronyms
        like "RDR2");
     c) Symmetric acronym + token matching: handles shorthand vs full title such as
        "Zelda TOTK" <-> "The Legend of Zelda: Tears of the Kingdom" ("totk" = initials
        of contiguous span ["tears", "of", "the", "kingdom"]), while requiring at least
        one non-stopword core word match and >=50% token coverage of the longer title
        so unrelated subtitles ("Zelda BOTW", "Zelda: Link's Awakening") do not collide;
     d) High-threshold `difflib.SequenceMatcher` (>= 0.86) fallback for minor typos/omitted
        articles without requiring any external fuzzy dependency.
   - Platform aliases ("Switch" == "Nintendo Switch", "PS5" == "PlayStation 5") are
     canonicalized during comparison while keeping "Switch" vs "Switch 2" vs "PS5" distinct.
   - Media types ("game" -> "Games", "film" -> "Movies", "boek" -> "Books", "muziek" -> "Music")
     are canonicalized across Dutch Paperless categories and the English UI categories.
"""

import functools
import re
import threading
import unicodedata
import uuid
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import List, Optional, Tuple

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from models import ALLOWED_SOURCES, ItemSource, MediaItem

_SOURCE_ALIASES = {
    "google_sheets": "sheets",
    "gemini_webhook": "gemini",
}

_MEDIA_TYPE_ALIASES = {
    "game": "Games",
    "games": "Games",
    "spel": "Games",
    "spellen": "Games",
    "videogame": "Games",
    "video game": "Games",
    "film": "Movies",
    "films": "Movies",
    "movie": "Movies",
    "movies": "Movies",
    "blu-ray": "Movies",
    "bluray": "Movies",
    "dvd": "Movies",
    "tv": "Movies",
    "boek": "Books",
    "boeken": "Books",
    "book": "Books",
    "books": "Books",
    "comic": "Books",
    "comics": "Books",
    "manga": "Books",
    "strip": "Books",
    "muziek": "Music",
    "music": "Music",
    "cd": "Music",
    "vinyl": "Music",
    "lp": "Music",
    "album": "Music",
    "verzamelkaart": "Collectibles",
    "verzamelkaarten": "Collectibles",
    "kaart": "Collectibles",
    "card": "Collectibles",
    "cards": "Collectibles",
    "trading card": "Collectibles",
    "tcg": "Collectibles",
    "collectible": "Collectibles",
    "collectibles": "Collectibles",
    "other": "Other",
    "overig": "Other",
}

_PLATFORM_ALIASES = {
    "nintendo switch": "nintendo switch",
    "switch": "nintendo switch",
    "nsw": "nintendo switch",
    "ns": "nintendo switch",
    "nintendo switch 2": "nintendo switch 2",
    "nintendo switch2": "nintendo switch 2",
    "switch 2": "nintendo switch 2",
    "switch2": "nintendo switch 2",
    "nswitch 2": "nintendo switch 2",
    "nsw2": "nintendo switch 2",
    "ns2": "nintendo switch 2",
    "playstation 5": "playstation 5",
    "ps5": "playstation 5",
    "ps 5": "playstation 5",
    "playstation 4": "playstation 4",
    "ps4": "playstation 4",
    "ps 4": "playstation 4",
    "playstation 3": "playstation 3",
    "ps3": "playstation 3",
    "ps 3": "playstation 3",
    "xbox series x": "xbox series",
    "xbox series s": "xbox series",
    "xbox series x s": "xbox series",
    "xbox series": "xbox series",
    "xsx": "xbox series",
    "xss": "xbox series",
    "xbox one": "xbox one",
    # IGDB spells these out ("PlayStation Vita", "Xbox 360"); the classifier and shops abbreviate (2026-11-28).
    "xbox 360": "xbox 360",
    "xbox360": "xbox 360",
    "x360": "xbox 360",
    "playstation vita": "playstation vita",
    "ps vita": "playstation vita",
    "psvita": "playstation vita",
    "vita": "playstation vita",
    "psv": "playstation vita",
    "playstation portable": "psp",
    "psp": "psp",
    "android": "android",
    "ios": "ios",
    "iphone": "ios",
    "ipad": "ios",
    "4k uhd blu ray": "4k blu-ray",
    "4k blu ray": "4k blu-ray",
    "4k uhd": "4k blu-ray",
    "uhd blu ray": "4k blu-ray",
    "blu ray": "blu-ray",
    "bluray": "blu-ray",
    "bd": "blu-ray",
    "blu ray 3d": "blu-ray 3d",
    "bluray 3d": "blu-ray 3d",
    "3d blu ray": "blu-ray 3d",
    "3d bluray": "blu-ray 3d",
    "dvd": "dvd",
    "pc": "pc",
    "windows": "pc",
    "hardcover": "hardcover",
    "paperback": "paperback",
    "vinyl": "vinyl",
    "lp": "vinyl",
    "cd": "cd",
    "audio cd": "cd",
}

# The stored spelling per alias group, so one platform shows once in filters and charts: "Switch" and
# "Nintendo Switch" were two platforms in Insights (2026-11-29). Mostly the spelling most items already had.
_PLATFORM_NAMES = {
    "nintendo switch": "Nintendo Switch",
    "nintendo switch 2": "Nintendo Switch 2",
    "playstation 5": "PS5",
    "playstation 4": "PS4",
    "playstation 3": "PS3",
    "playstation vita": "PS Vita",
    "psp": "PSP",
    "xbox series": "Xbox Series X|S",
    "xbox one": "Xbox One",
    "xbox 360": "Xbox 360",
    "android": "Android",
    "ios": "iOS",
    "pc": "PC",
    "4k blu-ray": "4K UHD Blu-ray",
    "blu-ray": "Blu-ray",
    "blu-ray 3d": "Blu-ray 3D",
    "dvd": "DVD",
    "hardcover": "Hardcover",
    "paperback": "Paperback",
    "vinyl": "Vinyl",
    "cd": "CD",
}

_STOPWORDS = frozenset(
    {
        "the",
        "a",
        "an",
        "of",
        "and",
        "in",
        "on",
        "to",
        "for",
        "with",
        "at",
        "by",
        "de",
        "het",
        "een",
        "van",
        "en",
    }
)

_ROMAN_SEQUELS = frozenset({"ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"})
# A sequel number written as a digit and as a numeral is the same installment ("Diablo 3" = "Diablo III";
# IGDB uses the numeral, invoices often the digit; 2026-11-28: Diablo 3, Mafia 3 found but rejected).
_DIGIT_TO_ROMAN = {"2": "ii", "3": "iii", "4": "iv", "5": "v", "6": "vi", "7": "vii", "8": "viii", "9": "ix", "10": "x"}


def _roman_sequels(norm: str) -> str:
    return " ".join(_DIGIT_TO_ROMAN.get(t, t) for t in norm.split())


_BRACKET_TAG_RE = re.compile(
    r"[\(\[][^\)\]]*(?:switch\s*2?|ps[345]|playstation|xbox|pc|4k|uhd|blu-?ray|dvd|pal|eu|nl|uk|us|edition|deluxe|goty|steelbook)[^\)\]]*[\)\]]",
    re.IGNORECASE,
)

_EDITION_SUFFIX_RE = re.compile(
    r"(?:[\s:\-]+)?"
    r"\b(?:"
    r"(?:deluxe|collector'?s?|ultimate|gold|complete|definitive|limited|special|standard|epic|anniversary|steelbook|launch|day\s+one|game\s+of\s+the\s+year|goty|physical|retail)\s+edition"
    r"|game\s+of\s+the\s+year"
    r"|goty"
    r"|director'?s?\s+cut"
    r"|hd\s+remaster(?:ed)?"
    r"|remastered"
    r"|deluxe"
    r")\s*$",
    re.IGNORECASE,
)


def normalize_source(source: Optional[str]) -> str:
    raw = (source or "manual").strip().lower()
    canonical = _SOURCE_ALIASES.get(raw, raw)
    if canonical not in ALLOWED_SOURCES:
        raise ValueError(f"Unsupported source '{source}'. Must be one of: {', '.join(ALLOWED_SOURCES)}")
    return canonical


def normalize_media_type(media_type: Optional[str]) -> Optional[str]:
    if not media_type:
        return None
    cleaned = media_type.strip()
    if not cleaned:
        return None
    return _MEDIA_TYPE_ALIASES.get(cleaned.lower(), cleaned)


# Importers that know neither platform nor type use these; routes must not spell their own.
UNKNOWN_PLATFORM = "Physical"  # matches any platform and is overwritten by the first real one
DEFAULT_MEDIA_TYPE = "Games"
_UNKNOWN_PLATFORMS = {None, "physical"}

# A film's or album's format reaches us as its edition: the Paperless classifier gives a platform for games only
# (2026-11-28: 21 films from invoices stood on "Physical" with edition "Blu-ray" or "4K UHD Blu-ray", and all 64
# albums with "CD" or "Vinyl LP").
_BLU_RAY = re.compile(r"blu-?\s?ray", re.I)
# "4K" alone is a restoration or a remaster ("4K Remastered", "4K Restoration Blu-ray" is a plain Blu-ray); it
# means UHD only next to the disc word. "UHD" and "Ultra HD" always do. 2026-11-28.
_UHD = re.compile(r"\b(?:uhd|ultra\s*hd)\b|\b4k\s*(?:blu-?\s?ray|disc)|(?:blu-?\s?ray|disc)\s*4k\b", re.I)
_PLAIN_DVD = re.compile(r"\s*(?:\d+\s*[x-]?\s*)?dvd(?:\s*(?:box\s*set|boxset|box|set|collection|discs?))?\s*", re.I)
_VINYL = re.compile(r"\b(?:vinyl|lp)\b|\d\s*lp\b", re.I)
_CD = re.compile(r"(?:\b|\d)cd\b", re.I)
FORMAT_TYPES = ("Movies", "Music")


def format_platform(
    media_type: Optional[str], edition: Optional[str], title: str = "", completeness: Optional[str] = None
) -> Optional[str]:
    """The platform for a film or album sent without one, in the names Snap uses; None when the edition does not say."""
    if media_type not in FORMAT_TYPES:
        return None
    if completeness == "digital":
        return "Digital"
    ed = edition or ""
    if media_type == "Music":
        return "Vinyl" if _VINYL.search(ed) else "CD" if _CD.search(ed) else None
    if _UHD.search(ed):
        return "4K UHD Blu-ray"
    if _BLU_RAY.search(ed):
        return "Blu-ray 3D" if re.search(r"\b3d\b", f"{ed} {title}", re.I) else "Blu-ray"
    # Only a plain "DVD", also "2-DVD" or "DVD Box": "Includes DVD and Digital Copy" comes with a Blu-ray.
    return "DVD" if _PLAIN_DVD.fullmatch(ed) else None


# Shop codes on invoice lines: "NSW2 ZELDA OCARINA OF TIME NL" -> "ZELDA OCARINA OF TIME".
_SKU_PREFIX = re.compile(
    r"^(?:(?:NSW2|NSW|NS2|PS[345]|XSX|XB1|XBX)(?:\s+HAC)?|HAC|Nintendo\s+Switch\s*2?|PlayStation\s*[345])\s+",
    re.I,
)
# Codes that are also words count in upper case only: matched case-insensitively they ate real titles
# ("Let It Be", "Full Steam", "The Skeleton Key"). Shop-only words and "Steam key" phrases count in any case.
# "LE" = limited edition on Dutch invoices; "versie" is Dutch only, the English "Version" is part of titles
# ("Pokémon FireRed Version").
_REGION_SUFFIX = re.compile(
    r"\s*[(\[]?(?:\b(?:NL|HOL|EU|UK|FR|DE|BE|PC|GLOBAL|KEY|STEAM|GOG|LE|PEGI\s*\d+)\b"
    r"|(?i:\b(?:altergift|battle\.?net|versie)\b|\b(?:steam|gog|pc|cd)\s+key\b))[)\]]?$"
)
# Codes that are also English words. A whole invoice line is upper case, so there "THE BEATLES LET IT BE" and
# "THE SKELETON KEY" lost their last word; in an all-caps title they only count behind another code
# ("ZELDA NL KEY"). 2026-11-28.
_WORD_CODES = {"BE", "DE", "KEY", "LE", "STEAM", "GLOBAL"}
_TRADEMARK_RE = re.compile(r"[®™©]")


def strip_shop_codes(title: str) -> str:
    cleaned = _TRADEMARK_RE.sub("", title.strip())
    cleaned = _SKU_PREFIX.sub("", cleaned)
    upper = cleaned.isupper()
    for _ in range(5):
        m = _REGION_SUFFIX.search(cleaned)
        if m and upper and m.group(0).strip(" ([)]") in _WORD_CODES:
            before = _REGION_SUFFIX.search(cleaned[: m.start()].rstrip(" -:"))
            if not before or before.group(0).strip(" ([)]") in _WORD_CODES:
                break
        updated = _REGION_SUFFIX.sub("", cleaned).strip(" -:")
        if updated == cleaned:
            break
        cleaned = updated
    return cleaned or title


def normalize_platform(platform: Optional[str]) -> Optional[str]:
    if not platform:
        return None
    cleaned = unicodedata.normalize("NFKD", platform)
    cleaned = "".join(ch for ch in cleaned if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", cleaned.lower())
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return None
    return _PLATFORM_ALIASES.get(cleaned, cleaned)


def canonical_platform(platform: Optional[str]) -> Optional[str]:
    """The stored name of a known platform ("switch" -> "Nintendo Switch"); an unknown one is kept as written."""
    return _PLATFORM_NAMES.get(normalize_platform(platform) or "", platform)


def normalize_title(title: str) -> str:
    if not title:
        return ""
    text = unicodedata.normalize("NFKD", title)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().strip()
    text = _BRACKET_TAG_RE.sub(" ", text)
    # Iteratively strip stacked edition suffixes (e.g. "Remastered - Deluxe Edition")
    for _ in range(3):
        updated = _EDITION_SUFFIX_RE.sub("", text).strip(" :-–—")
        if updated == text:
            break
        text = updated
    text = text.replace("&", " and ")
    # Letters and digits of any script: with only [a-z0-9], "Ведьмак 3" and "Метро 3" both became "3"
    # and merged (review 2026-11-29). ASCII titles normalize as before.
    text = re.sub(r"[^\w\s]|_", " ", text)
    return " ".join(text.split())


def _span_acronyms(tokens: List[str]) -> List[str]:
    """Build acronym strings from a contiguous slice of tokens."""
    if len(tokens) < 2:
        return []
    full = "".join(t if t.isdigit() else t[0] for t in tokens)
    non_stop_tokens = [t for t in tokens if t not in _STOPWORDS]
    results = [full]
    if len(non_stop_tokens) >= 2:
        no_stop = "".join(t if t.isdigit() else t[0] for t in non_stop_tokens)
        if no_stop != full:
            results.append(no_stop)
    return results


def _acronym_subset_match(short_toks: List[str], long_toks: List[str]) -> bool:
    if not short_toks or not long_toks or len(short_toks) > len(long_toks):
        return False

    used_long: set[int] = set()
    direct_core_matches = 0
    used_acronym = False

    for tok in short_toks:
        matched = False
        # 1. Try direct token match first
        for idx, ltok in enumerate(long_toks):
            if idx in used_long:
                continue
            if tok == ltok or (len(tok) >= 4 and len(ltok) >= 4 and SequenceMatcher(None, tok, ltok).ratio() >= 0.85):
                used_long.add(idx)
                if tok not in _STOPWORDS and len(tok) >= 3:
                    direct_core_matches += 1
                matched = True
                break
        if matched:
            continue

        # 2. Try acronym expansion over a contiguous unused span of >= 2 tokens
        if 2 <= len(tok) <= 8:
            for start in range(len(long_toks)):
                if start in used_long:
                    continue
                for end in range(start + 2, min(len(long_toks), start + 8) + 1):
                    if any(i in used_long for i in range(start, end)):
                        break
                    if tok in _span_acronyms(long_toks[start:end]):
                        used_long.update(range(start, end))
                        used_acronym = True
                        matched = True
                        break
                if matched:
                    break

        if not matched:
            return False

    if direct_core_matches == 0:
        return False

    coverage = len(used_long) / len(long_toks)
    if used_acronym:
        return coverage >= 0.5 or len(used_long) >= 4

    # Without acronym expansion, require substantial bidirectional coverage
    # so a single franchise keyword ("Zelda") does not swallow full titles.
    long_non_stop = [i for i, t in enumerate(long_toks) if t not in _STOPWORDS]
    matched_non_stop = sum(1 for i in long_non_stop if i in used_long)
    if len(long_non_stop) <= 1:
        return matched_non_stop == len(long_non_stop)
    return matched_non_stop >= 2 and coverage >= 0.5


_SUBTITLE_SEP_RE = re.compile(r"\s+[-–—]\s+|\s*:\s+")


def _truncated_prefix_match(raw: str, other_norm: str) -> bool:
    """A shop subject cut off with an ellipsis ("World of Warcraft: M...") matches the title it starts."""
    text = (raw or "").rstrip()
    if not (text.endswith("...") or text.endswith("…")):
        return False
    prefix = normalize_title(text.rstrip(".… "))
    return len(prefix) >= 12 and other_norm.startswith(prefix) and other_norm != prefix


def _has_extra_subtitle(raw: str, own_norm: str, other: str, other_norm: str) -> bool:
    """True when `raw` is `other` (or a match for it) plus a subtitle after `-`, `–`, or `:`."""
    other_tokens = set(other_norm.split())
    for match in _SUBTITLE_SEP_RE.finditer(raw):
        head = raw[: match.start()]
        norm_head = normalize_title(head)
        if not norm_head or norm_head == own_norm:
            continue
        if norm_head == other_norm:
            return True
        tail_norm = normalize_title(raw[match.end() :])
        tail_tokens = [t for t in tail_norm.split() if t not in _STOPWORDS] or tail_norm.split()
        if tail_tokens and not all(t in other_tokens for t in tail_tokens) and titles_match(head, other):
            return True
    return False


def titles_match(title_a: str, title_b: str) -> bool:
    na = normalize_title(title_a)
    nb = normalize_title(title_b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    plain_a, plain_b = na, nb
    na, nb = _roman_sequels(na), _roman_sequels(nb)
    if na == nb:
        return True
    if _truncated_prefix_match(title_a, nb) or _truncated_prefix_match(title_b, na):
        return True

    # Guard against merging different numbered sequels ("Spider-Man" vs "Spider-Man 2")
    digits_a = set(re.findall(r"\d+", na))
    digits_b = set(re.findall(r"\d+", nb))
    if digits_a != digits_b:
        return False

    toks_a = na.split()
    toks_b = nb.split()

    romans_a = {t for t in toks_a if t in _ROMAN_SEQUELS}
    romans_b = {t for t in toks_b if t in _ROMAN_SEQUELS}
    if romans_a != romans_b:
        if romans_a and romans_b:  # "Final Fantasy VII" vs "VIII": different sequels
            return False
        # One side has no numeral: allow it only if that title embeds it in an acronym ("FFVII").
        other_toks = toks_b if romans_a else toks_a
        if not all(any(r in ot and len(ot) >= 3 for ot in other_toks) for r in romans_a | romans_b):
            return False

    if _has_extra_subtitle(title_a, plain_a, title_b, plain_b) or _has_extra_subtitle(
        title_b, plain_b, title_a, plain_a
    ):
        return False

    if SequenceMatcher(None, na, nb).ratio() >= 0.86:
        # Ensure high string-similarity match still shares at least one non-stopword core word
        core_a = {t for t in toks_a if t not in _STOPWORDS and len(t) >= 3}
        core_b = {t for t in toks_b if t not in _STOPWORDS and len(t) >= 3}
        if core_a & core_b:
            return True

    return _acronym_subset_match(toks_a, toks_b) or _acronym_subset_match(toks_b, toks_a)


def _clean(val: Optional[str]) -> Optional[str]:
    return val.strip() or None if val else None


def _is_empty(val: object) -> bool:
    return val is None or (isinstance(val, str) and val.strip() == "")


def _fill_empty_fields(item: MediaItem, **fields: object) -> None:
    if _is_empty(item.normalized_title) and item.title:
        item.normalized_title = normalize_title(item.title)
    for key, val in fields.items():
        if _is_empty(val):
            continue
        cur = getattr(item, key)
        if _is_empty(cur) or (key == "platform" and cur == "Physical"):
            setattr(item, key, val)


def copy_kind(completeness: Optional[str], account: Optional[str]) -> Tuple[str, str]:
    """A digital copy is its own item per store account; physical copies match each other."""
    if completeness == "digital":
        return ("digital", (account or "").strip().lower())
    return ("physical", "")


def _creators_conflict(a: Optional[str], b: Optional[str]) -> bool:
    """Two known creators with no shared word (ignoring initials/short particles) are different people."""
    na, nb = normalize_title(a or ""), normalize_title(b or "")
    if not na or not nb:
        return False
    ta = {t for t in na.split() if len(t) >= 3 and t not in _STOPWORDS}
    tb = {t for t in nb.split() if len(t) >= 3 and t not in _STOPWORDS}
    return bool(ta and tb and not (ta & tb))


def _book_head_matches(title_a: str, title_b: str) -> bool:
    """Match a short book spine ('Vegabijbel') against the same title with a long subtitle ('Vegabijbel: Van ...')."""
    for short_t, long_t in ((title_a, title_b), (title_b, title_a)):
        if ":" not in long_t or ":" in short_t:
            continue
        head = normalize_title(long_t.partition(":")[0])
        short_norm = normalize_title(short_t)
        if not head or short_norm != head:
            continue
        core = [t for t in short_norm.split() if t not in _STOPWORDS]
        if len(core) >= 2 or (core and len(core[0]) >= 6):
            return True
    return False


def _find_matching_item(
    session: Session,
    *,
    title: str,
    platform: Optional[str],
    media_type: Optional[str],
    barcode: Optional[str],
    creator: Optional[str] = None,
    kind: Tuple[str, str] = ("physical", ""),
    exclude: Optional[uuid.UUID] = None,
) -> Tuple[Optional[MediaItem], Optional[str]]:
    # 2. Barcode match within the same copy kind (physical vs digital per account)
    if barcode:
        for cand in session.exec(select(MediaItem).where(MediaItem.barcode == barcode)).all():
            if cand.id != exclude and copy_kind(cand.completeness, cand.account) == kind:
                return cand, "barcode"

    # 3. Normalized/fuzzy title match within same media_type and platform
    norm_in_title = normalize_title(title)
    if not norm_in_title:
        return None, None

    norm_in_mt = normalize_media_type(media_type)
    norm_in_plat = normalize_platform(platform)

    # An unknown platform (none, or the "Physical" placeholder that invoice sync uses)
    # matches any platform, so an invoice merges into the item a snap already added.
    # An exact platform match still wins over such a wildcard match.
    wildcard_matches: List[MediaItem] = []
    truncated = title.rstrip().endswith(("...", "…"))
    shop_free = strip_shop_codes(title)  # an invoice line after the item was renamed to its canonical title
    candidates = session.exec(select(MediaItem)).all()
    for cand in candidates:
        if cand.id == exclude:
            continue
        # PC games are digital: a key from a key shop (no store account known) is the copy on the account it was
        # redeemed on, so it may join that one digital PC copy as a wildcard (owner, 2026-11-26: Planet Zoo).
        cand_kind = copy_kind(cand.completeness, cand.account)
        pc_key = (
            norm_in_plat == "pc" and normalize_platform(cand.platform) == "pc" and "physical" in (kind[0], cand_kind[0])
        )
        if cand_kind != kind and not pc_key:
            continue
        cand_mt = normalize_media_type(cand.media_type)
        if norm_in_mt and cand_mt and norm_in_mt != cand_mt:
            continue
        if _creators_conflict(creator, cand.creator):
            continue

        cand_plat = normalize_platform(cand.platform)
        exact_plat = norm_in_plat == cand_plat
        if not exact_plat and norm_in_plat not in _UNKNOWN_PLATFORMS and cand_plat not in _UNKNOWN_PLATFORMS:
            continue

        cand_norm_title = cand.normalized_title or normalize_title(cand.title)
        title_hit = (
            cand_norm_title == norm_in_title
            or titles_match(title, cand.title)
            or (shop_free != title and titles_match(shop_free, cand.title))
            or (norm_in_mt == "Books" and _book_head_matches(title, cand.title))
        )
        if title_hit:
            if exact_plat and not pc_key and not truncated and (norm_in_mt is None) == (cand_mt is None):
                return cand, "title"
            wildcard_matches.append(cand)

    # A wildcard (unknown platform or media type, PC key, title cut off with "...") is only safe when it
    # points at one copy; with a PS4 and a Switch copy, or "Modern Warfare 2" and "3", don't guess.
    if len(wildcard_matches) == 1:
        return wildcard_matches[0], "title"
    return None, None


_MERGE_FIELDS = (
    "platform",
    "media_type",
    "year",
    "purchase_price",
    "current_value",
    "purchase_date",
    "store",
    "location_id",
    "barcode",
    "image_url",
    "edition",
    "completeness",
    "creator",
    "account",
    "rating",
    "summary",
    "external_url",
    "contents",
)


# One match-and-write at a time. The webhook runs in FastAPI's thread pool and n8n fires item after item without
# waiting, so an order mail and an invoice for the same game could both miss each other and create two items
# (review 2026-11-25). The enrich worker's merge takes the same lock. One uvicorn process: a thread lock is enough.
WRITE_LOCK = threading.RLock()


def _serialized(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with WRITE_LOCK:
            return fn(*args, **kwargs)

    return wrapper


@_serialized
def merge_into_existing(session: Session, item: MediaItem) -> Optional[MediaItem]:
    """Fold `item` into another item it now matches (after a rename to the canonical title), or return None.

    An invoice line ("EA Sports F1 25 - PS5") can miss the snapped item ("F1 25") and become its own item; the cover
    lookup later renames it to "F1 25". Its sources move to the matching item, empty fields there are filled, and
    `item` is deleted. Same rules as find_or_merge (copy kind, media type, platform). The caller commits.
    """
    match, _ = _find_matching_item(
        session,
        title=item.title,
        platform=item.platform,
        media_type=item.media_type,
        barcode=item.barcode,
        creator=item.creator,
        kind=copy_kind(item.completeness, item.account),
        exclude=item.id,
    )
    if not match:
        return None
    _fill_empty_fields(match, **{k: getattr(item, k) for k in _MERGE_FIELDS})
    for src in session.exec(select(ItemSource).where(ItemSource.item_id == item.id)).all():
        src.item_id = match.id
        session.add(src)
    match.updated_at = datetime.now(timezone.utc)
    session.add(match)
    session.flush()
    # The delete-orphan cascade would take sources that are still loaded in item.sources along: forget that list.
    session.expire(item, ["sources"])
    session.delete(item)
    return match


@_serialized
def find_or_merge(
    session: Session,
    *,
    title: str,
    platform: Optional[str] = None,
    media_type: Optional[str] = None,
    year: Optional[int] = None,
    purchase_price: Optional[float] = None,
    current_value: Optional[float] = None,
    purchase_date: Optional[datetime] = None,
    store: Optional[str] = None,
    location_id: Optional[uuid.UUID] = None,
    barcode: Optional[str] = None,
    image_url: Optional[str] = None,
    source: str = "manual",
    external_ref: Optional[str] = None,
    receipt_url: Optional[str] = None,
    mail_url: Optional[str] = None,
    mail_archive_url: Optional[str] = None,
    edition: Optional[str] = None,
    completeness: Optional[str] = None,
    creator: Optional[str] = None,
    account: Optional[str] = None,
    force: bool = False,
    dry_run: bool = False,
    _retried: bool = False,
) -> Tuple[MediaItem, bool, Optional[str]]:
    """Find an existing matching MediaItem and merge, or create a new MediaItem + ItemSource.

    When `dry_run=True` (used by `/api/media/snap` preview), performs matching without
    mutating the database and returns `(matched_or_preview_item, matched, match_reason)`.
    """
    retry_args = {k: v for k, v in locals().items() if k not in ("session", "_retried")}  # for the one retry
    clean_title = title.strip()
    clean_platform = canonical_platform(_clean(platform))
    clean_media_type = normalize_media_type(media_type)
    clean_barcode = _clean(barcode)
    clean_ref = _clean(external_ref)
    clean_store = _clean(store)
    clean_receipt_url = _clean(receipt_url)
    clean_image_url = _clean(image_url)
    clean_edition = _clean(edition)
    clean_creator = _clean(creator)
    clean_account = _clean(account)
    if normalize_platform(clean_platform) in _UNKNOWN_PLATFORMS:
        clean_platform = format_platform(clean_media_type, clean_edition, clean_title, completeness) or clean_platform
    canonical_source = normalize_source(source)
    norm_title = normalize_title(clean_title)
    now = datetime.now(timezone.utc)
    fill = dict(
        platform=clean_platform,
        media_type=clean_media_type,
        year=year,
        purchase_price=purchase_price,
        current_value=current_value,
        purchase_date=purchase_date,
        store=clean_store,
        location_id=location_id,
        barcode=clean_barcode,
        image_url=clean_image_url,
        edition=clean_edition,
        completeness=completeness,
        creator=clean_creator,
        account=clean_account,
    )
    # Per-purchase fields on the ItemSource (one item can be bought more than once).
    src_fields = dict(
        receipt_url=clean_receipt_url,
        mail_url=_clean(mail_url),
        mail_archive_url=_clean(mail_archive_url),
        purchase_date=purchase_date,
        purchase_price=purchase_price,
        store=clean_store,
        image_url=clean_image_url,
    )

    # 1. external_ref: the same purchase line sent again (always idempotent, even if force=True).
    # A ref must identify one purchased item, not a whole document: a second product with the same ref
    # is taken for a repeat of the first.
    existing_src = (
        session.exec(select(ItemSource).where(ItemSource.external_ref == clean_ref)).first() if clean_ref else None
    )
    if existing_src:
        existing_item = existing_src.item
        if dry_run:
            return existing_item, True, "external_ref"
        _fill_empty_fields(existing_item, **fill)
        existing_item.updated_at = now
        for src_key, src_val in src_fields.items():
            if not _is_empty(src_val) and _is_empty(getattr(existing_src, src_key)):
                setattr(existing_src, src_key, src_val)
        session.add(existing_item)
        session.add(existing_src)
        session.commit()
        session.refresh(existing_item)
        return existing_item, True, "external_ref"

    # 2 & 3. Barcode / Title dedupe unless force=True
    matched_item, reason = (None, None)
    if not force:
        matched_item, reason = _find_matching_item(
            session,
            title=clean_title,
            platform=clean_platform,
            media_type=clean_media_type,
            barcode=clean_barcode,
            creator=clean_creator,
            kind=copy_kind(completeness, account),
        )
    if matched_item:
        if dry_run:
            return matched_item, True, reason
        _fill_empty_fields(matched_item, **fill)
        matched_item.updated_at = now
        item = matched_item
    else:
        item = MediaItem(
            title=clean_title,
            normalized_title=norm_title,
            source=canonical_source,
            created_at=now,
            updated_at=now,
            **fill,
        )
        if dry_run:
            return item, False, None
    session.add(item)
    session.flush()
    session.add(
        ItemSource(item_id=item.id, source=canonical_source, external_ref=clean_ref, created_at=now, **src_fields)
    )
    try:
        session.commit()
    except IntegrityError:
        # Another request stored this external_ref a moment ago: the retry finds it in step 1.
        session.rollback()
        if clean_ref and not _retried:
            return find_or_merge(session, **retry_args, _retried=True)
        raise
    session.refresh(item)
    return item, bool(matched_item), reason


def search_media_items(
    session: Session,
    *,
    q: Optional[str] = None,
    media_type: Optional[str] = None,
    platform: Optional[str] = None,
) -> List[MediaItem]:
    query = select(MediaItem)
    if media_type:
        norm_mt = normalize_media_type(media_type) or media_type
        query = query.where(col(MediaItem.media_type).ilike(f"%{norm_mt}%"))
    if platform:
        query = query.where(col(MediaItem.platform).ilike(f"%{platform}%"))
    query = query.order_by(col(MediaItem.created_at).desc())
    items = list(session.exec(query).all())
    if not q:
        return items
    # Matched in Python: box-set films live in JSON, whose text escapes non-ASCII ("Pok\u00e9mon"),
    # so a SQL ilike on it misses them. shortcut: scans the whole collection; fine for one household,
    # move to a contents table or a Postgres jsonb query if it grows to many thousands of items.
    ql = q.lower()
    return [
        i
        for i in items
        if any(ql in (v or "").lower() for v in (i.title, i.creator, i.barcode, i.platform, i.store))
        or any(c.get("owned", True) and ql in c.get("title", "").lower() for c in i.contents or [])
    ]
