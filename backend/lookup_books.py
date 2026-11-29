"""Books: Open Library, with Apple Books and KB (Dutch national library) + Biblion covers as fallbacks."""

import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

import httpx

from lookup_http import Keys, _request, logger
from lookup_match import Hit, _best, _meta, _score, search_title
from models import MediaItem

# Format words on invoices that are not part of the book title ("TMNT THE LAST RONIN HC").
_BOOK_FORMAT = re.compile(
    r"\b(hc|tpb|hb|pb|hardcover|hardback|paperback|softcover|graphic\s+novel)\b\.?",
    re.I,
)
_ACRONYM = re.compile(
    r"\b[b-df-hj-np-tv-z]{2,6}\b", re.I
)  # vowel-less words like TMNT or DC (GTA has a vowel and stays)


def _biblion_url(isbn: str) -> str:
    return (
        f"https://cover.biblion.nl/coverlist.dll?doctype=morebutton&bibliotheek=oba&style=0"
        f"&ppn=&isbn={isbn}&lid=&aut=&ti=&size=500"
    )


def _biblion_has_cover(client: httpx.Client, isbn: str) -> Optional[str]:
    url = _biblion_url(isbn)
    r = _request(client, "GET", url)
    ctype = r.headers.get("content-type", "")
    # Biblion returns a 42-byte image/gif placeholder when no cover exists.
    if r.status_code == 200 and ctype.startswith("image/") and ctype != "image/gif" and len(r.content) > 1000:
        return url
    return None


def _apple_books(client: httpx.Client, item: MediaItem, queries: List[str]) -> Optional[Hit]:
    for country in ("nl", "gb"):
        for q in queries:
            term = f"{q} {item.creator}".strip() if item.creator else q
            cands = _apple_books_search(client, term, country)
            best = _best(item, cands, check_year=False, title=q, unique_creator=True)
            if best:
                return Hit(best["url"], name=best["names"][0], meta=_meta(best))
    return None


def _apple_books_search(client: httpx.Client, term: str, country: str) -> List[Dict[str, Any]]:
    r = _request(
        client,
        "GET",
        "https://itunes.apple.com/search",
        params={"term": term, "media": "ebook", "country": country, "limit": 6},
    )
    r.raise_for_status()
    return [
        {
            "names": [res["trackName"]],
            "creator": res.get("artistName"),
            "url": res["artworkUrl100"].replace("100x100bb", "600x600bb"),
            "rating": _score(res.get("averageUserRating"), 20),
            "summary": re.sub(r"<[^>]+>", " ", res.get("description") or "").strip() or None,
            "external_url": res.get("trackViewUrl"),
        }
        for res in r.json().get("results", [])
        if res.get("trackName") and res.get("artworkUrl100")
    ]


def _kb_biblion(client: httpx.Client, item: MediaItem, queries: List[str]) -> Optional[Hit]:
    for q in queries:
        cql = f'dc.title all "{q}"'
        if item.creator:
            cql += f' and dc.creator all "{item.creator}"'
        r = _request(
            client,
            "GET",
            "https://jsru.kb.nl/sru/sru",
            params={
                "version": "1.2",
                "operation": "searchRetrieve",
                "x-collection": "GGC",
                "maximumRecords": "5",
                "query": cql,
            },
        )
        r.raise_for_status()
        root = ET.fromstring(r.content)
        cands = []
        for rec in root.iter():
            if not rec.tag.endswith("recordData"):
                continue
            titles = [el.text.strip() for el in rec.iter() if el.tag.endswith("}title") and el.text]
            creators = [el.text.strip() for el in rec.iter() if el.tag.endswith("}creator") and el.text]
            isbns = list(dict.fromkeys(re.findall(r"\b(97[89]\d{10})\b", ET.tostring(rec, encoding="unicode"))))
            if titles and isbns:
                full = f"{titles[0]}: {titles[1]}" if len(titles) > 1 else titles[0]
                cands.append({"names": [titles[0], full], "creator": " ".join(creators) or None, "isbns": isbns})
        best = _best(item, cands, check_year=False, title=q, unique_creator=True)
        if best:
            for isbn in best["isbns"]:
                url = _biblion_has_cover(client, isbn)
                if url:
                    return Hit(url, name=best["names"][0])
    return None


def _openlibrary(client: httpx.Client, item: MediaItem, keys: Keys) -> Optional[Hit]:
    isbn = "".join(ch for ch in (item.barcode or "") if ch.isdigit() or ch in "Xx")
    if len(isbn) in (10, 13):
        url = f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"
        if _request(client, "HEAD", url).status_code == 200:
            return Hit(url)
        bib = _biblion_has_cover(client, isbn)
        if bib:
            return Hit(bib)
    title = " ".join(_BOOK_FORMAT.sub(" ", search_title(item)).split()) or search_title(item)
    # Open Library does not expand "TMNT"; retry without such acronyms, the matcher still maps them.
    stripped = " ".join(_ACRONYM.sub(" ", title).split())
    # Subtitle suffixes like ": Revised and Expanded" often yield 0 results on Open Library.
    colon_base = title.partition(":")[0].strip(" :-") if ":" in title else ""
    queries = list(dict.fromkeys(q for q in (title, stripped, colon_base) if q))
    for q in queries:
        cands = _openlibrary_search(client, q, item.creator)
        # The acronym-stripped query still matches on the full title; the matcher maps acronyms itself.
        best = _best(item, cands, check_year=False, title=q if q == colon_base else title, unique_creator=True)
        if best:
            return Hit(best["url"], name=best["names"][0], meta=_meta(best))
    for fallback in (_apple_books, _kb_biblion):
        try:
            hit = fallback(client, item, queries)
            if hit:
                return hit
        except httpx.HTTPError as exc:
            logger.warning("book fallback %s failed for %s: %s", fallback.__name__, item.title, exc)
    return None


def _openlibrary_search(client: httpx.Client, q: str, creator: Optional[str]) -> List[Dict[str, Any]]:
    params: Dict[str, Any] = {
        "q": q,
        "limit": 10,
        "fields": "key,title,subtitle,author_name,first_publish_year,cover_i,ratings_average",
    }
    if creator:
        params["author"] = creator
    r = _request(client, "GET", "https://openlibrary.org/search.json", params=params)
    r.raise_for_status()
    # Comics keep the series in the title and the story in the subtitle; match on both.
    return [
        {
            "names": [f"{d['title']}: {d['subtitle']}" if d.get("subtitle") else d["title"]],
            "creator": " ".join(d.get("author_name") or []) or None,
            "year": d.get("first_publish_year"),
            "url": f"https://covers.openlibrary.org/b/id/{d['cover_i']}-L.jpg?default=false",
            "rating": _score(d.get("ratings_average"), 20),
            "external_url": f"https://openlibrary.org{d['key']}" if d.get("key") else None,
        }
        for d in r.json().get("docs", [])
        if d.get("cover_i") and d.get("title")
    ]
