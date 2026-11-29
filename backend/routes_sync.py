import csv
import hmac
import io
import os
import re
import urllib.request
from datetime import datetime
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from pydantic import ConfigDict, field_validator, model_validator
from sqlmodel import Session, col, select

import enrich
from database import get_session
from dedupe import DEFAULT_MEDIA_TYPE, UNKNOWN_PLATFORM, find_or_merge, normalize_source, normalize_title
from models import AppSettings, HttpLink, Location, MediaCreate

# Sheet header -> field, by word prefix; the first rule that fits a header wins, so "Store Name" is the
# store and "Location" is not a category (substring matching read it as "cat").
SHEET_COLUMNS = [
    ("store", ("store", "shop", "winkel", "retailer")),
    ("location", ("loc", "shelf", "plank")),
    ("purchase_date", ("date", "datum")),
    ("current_value", ("val", "waarde", "worth")),
    ("purchase_price", ("price", "prijs", "cost", "paid")),
    ("platform", ("plat", "format", "console")),
    ("media_type", ("cat", "type")),
    ("year", ("year", "jaar")),
    ("barcode", ("bar", "upc", "isbn", "ean")),
    ("external_ref", ("ref",)),
    ("receipt_url", ("receipt", "bon")),
    ("creator", ("author", "artist", "creator", "auteur", "artiest")),
    ("title", ("title", "titel", "name", "naam")),
]

router = APIRouter(prefix="/api/sync", tags=["sync"])


def verify_webhook_token(
    x_webhook_token: Optional[str] = Header(default=None, alias="X-Webhook-Token"),
) -> None:
    expected = os.environ.get("WEBHOOK_TOKEN", "")
    if not expected or not x_webhook_token or not hmac.compare_digest(x_webhook_token, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing webhook token")


def _parse_datetime(raw: Any) -> Optional[datetime]:
    """ISO ("2026-11-01", "2026-11-01T10:00:00Z") or day first ("01-11-2026", "1/11/2026"); else None."""
    if isinstance(raw, datetime) or raw is None:
        return raw
    text = str(raw).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        pass
    m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", text)
    try:
        return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
    except ValueError:
        return None


def _parse_float(raw: Any) -> Optional[float]:
    """ "59.99", "€ 59,99" and "1.299,00" (the last separator is the decimal one); else None."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    cleaned = re.sub(r"[^\d.,-]", "", str(raw))
    if "," in cleaned and "." in cleaned:
        thousands = "." if cleaned.rfind(",") > cleaned.rfind(".") else ","
        cleaned = cleaned.replace(thousands, "")
    try:
        return float(cleaned.replace(",", "."))
    except ValueError:
        return None


def get_csv_export_url(url: str) -> str:
    """Converts a standard Google Sheets sharing URL to a CSV export URL."""
    match = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url)
    if match:
        sheet_id = match.group(1)
        gid_match = re.search(r"[#&]gid=([0-9]+)", url)
        gid = gid_match.group(1) if gid_match else "0"
        return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
    return url


def _resolve_location_id(session: Session, raw_name: Any):
    name = str(raw_name or "").strip()
    if not name:
        return None
    loc = session.exec(select(Location).where(col(Location.name).ilike(name))).first()
    if not loc:
        loc = Location(name=name)
        session.add(loc)
        session.commit()
        session.refresh(loc)
    return loc.id


@router.post("/sheets")
def sync_google_sheet(background: BackgroundTasks, session: Session = Depends(get_session)) -> Dict[str, Any]:
    settings = session.get(AppSettings, 1)
    if not settings or not settings.google_sheet_url:
        raise HTTPException(
            status_code=400,
            detail="Google Sheet URL is not configured. Please set it in Settings.",
        )

    export_url = get_csv_export_url(settings.google_sheet_url.strip())
    if urlparse(export_url).scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="Google Sheet URL must start with http:// or https://.")

    try:
        req = urllib.request.Request(
            export_url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; MediaOverviewTracker/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=15) as response:
            content = response.read().decode("utf-8")
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to fetch Google Sheet: {e}. Make sure the Sheet is shared "
            "('Anyone with link can view' or published to web).",
        ) from e

    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames:
        return {"status": "ok", "imported_count": 0, "merged_count": 0, "skipped_count": 0, "message": "Empty sheet"}

    col_map: Dict[str, str] = {}
    for header in reader.fieldnames:
        words = re.findall(r"[a-z]+", header.lower())
        for field, prefixes in SHEET_COLUMNS:
            if field not in col_map.values() and any(w.startswith(p) for w in words for p in prefixes):
                col_map[header] = field
                break
    by_field = {field: header for header, field in col_map.items()}
    if "title" not in by_field:
        raise HTTPException(status_code=400, detail="The sheet has no Title column.")

    def cell(row: Dict[str, str], field: str) -> Optional[str]:
        return (row.get(by_field.get(field, ""), "") or "").strip() or None

    imported_count = merged_count = skipped_count = 0
    seen: Dict[str, int] = {}
    for row in reader:
        title = cell(row, "title")
        if not title:
            skipped_count += 1
            continue
        platform = cell(row, "platform")
        # Rows have no id of their own: title + platform + "nth such row" makes a re-import idempotent
        # (it used to add a purchase per run) and still keeps two copies listed on two rows apart.
        key = f"{normalize_title(title)}|{(platform or '').lower()}"
        seen[key] = seen.get(key, 0) + 1
        year = re.sub(r"\D", "", cell(row, "year") or "")
        item, merged, _ = find_or_merge(
            session,
            title=title,
            platform=platform or UNKNOWN_PLATFORM,
            media_type=cell(row, "media_type") or DEFAULT_MEDIA_TYPE,
            year=int(year) if year else None,
            purchase_price=_parse_float(cell(row, "purchase_price")),
            current_value=_parse_float(cell(row, "current_value")),
            purchase_date=_parse_datetime(cell(row, "purchase_date")),
            store=cell(row, "store"),
            barcode=cell(row, "barcode"),
            location_id=_resolve_location_id(session, cell(row, "location")),
            creator=cell(row, "creator"),
            external_ref=cell(row, "external_ref") or f"sheets:{key}|{seen[key]}",
            receipt_url=cell(row, "receipt_url"),
            source="sheets",
        )
        if enrich.needs_enrich(item):
            background.add_task(enrich.enrich_in_background, item.id)
        if merged:
            merged_count += 1
        else:
            imported_count += 1

    return {
        "status": "ok",
        "imported_count": imported_count,
        "merged_count": merged_count,
        "skipped_count": skipped_count,
        "message": f"Imported {imported_count} new item(s), {merged_count} already known"
        + (f", {skipped_count} row(s) without a title skipped." if skipped_count else "."),
    }


class WebhookItem(MediaCreate):
    """One purchased item from Paperless/n8n. Lenient on types (numbers as text, "59,99"), strict on meaning."""

    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)

    location: Optional[str] = None  # a location name; created when new
    categorie: Optional[str] = None  # the n8n classifier's name for media_type
    author: Optional[str] = None
    artist: Optional[str] = None
    mail_url: HttpLink = None
    mail_archive_url: HttpLink = None
    source: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def _blank_is_missing(cls, data: Any) -> Any:
        """Automation sends "" for what it does not know; that is "not given", not an invalid year or id."""
        if isinstance(data, dict):
            return {k: (None if isinstance(v, str) and not v.strip() else v) for k, v in data.items()}
        return data

    _amount = field_validator("purchase_price", "current_value", mode="before")(lambda v: _parse_float(v))
    _date = field_validator("purchase_date", mode="before")(lambda v: _parse_datetime(v))


@router.post("/webhook", dependencies=[Depends(verify_webhook_token)])
def receive_sync_webhook(
    payload: WebhookItem,
    background: BackgroundTasks,
    session: Session = Depends(get_session),
) -> Dict[str, Any]:
    """
    Authenticated webhook for Paperless/n8n or other automation: one item per call, through
    find_or_merge(). `external_ref` must identify that one purchased item, so a re-send is harmless.
    """
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Missing required field 'title'")
    ref = (payload.external_ref or "").strip() or None
    source = payload.source or ("paperless" if (ref or "").startswith("paperless") else "gemini")
    try:
        normalize_source(source)  # before a location is created for a request that fails
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    item, merged, reason = find_or_merge(
        session,
        **payload.model_dump(
            include={
                "title",
                "year",
                "purchase_price",
                "current_value",
                "purchase_date",
                "store",
                "barcode",
                "image_url",
                "receipt_url",
                "mail_url",
                "mail_archive_url",
                "edition",
                "force",
                # A digital purchase (PlayStation Store, Steam, eShop) is its own copy per store account.
                "completeness",
                "account",
            }
        ),
        platform=(payload.platform or "").strip() or UNKNOWN_PLATFORM,
        media_type=payload.media_type or payload.categorie or DEFAULT_MEDIA_TYPE,
        location_id=_resolve_location_id(session, payload.location),
        source=source,
        external_ref=ref,
        creator=payload.creator or payload.author or payload.artist,
    )

    if enrich.needs_enrich(item):
        background.add_task(enrich.enrich_in_background, item.id)

    return {
        "status": "ok",
        "merged": merged,
        "item_id": str(item.id),
        "title": item.title,
        "match_reason": reason,
    }
