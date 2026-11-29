import os
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from sqlmodel import Session, select

import covers
import enrich
import lookup_tmdb
from ai_service import SNAP_PROMPT, parse_media_image, parse_snap_json, vision_config
from database import get_session
from dedupe import canonical_platform, find_or_merge, normalize_media_type, normalize_title, search_media_items
from lookup_http import NoKey
from models import (
    AppSettings,
    CoverCandidate,
    CoverPick,
    ItemSource,
    MediaCreate,
    MediaCreateResponse,
    MediaItem,
    MediaItemRead,
    MediaUpdate,
    SnapBatchResponse,
    SnapPaste,
    SnapResponse,
)

router = APIRouter(prefix="/api/media", tags=["media"])

ALLOWED_IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


def _get_item(session: Session, item_id: uuid.UUID) -> MediaItem:
    """The item, or a 404. A helper, not a dependency: a dependency would answer 404 before a bad body's 422."""
    item = session.get(MediaItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Media item not found")
    return item


@router.get("/", response_model=List[MediaItem])
def list_media(
    q: Optional[str] = None,
    media_type: Optional[str] = None,
    platform: Optional[str] = None,
    session: Session = Depends(get_session),
):
    return search_media_items(session, q=q, media_type=media_type, platform=platform)


@router.post("/enrich-missing")
def enrich_missing(
    background: BackgroundTasks,
    refresh_meta: bool = Query(default=False),
    session: Session = Depends(get_session),
):
    """Backfill: stock covers for items without one, clean titles for raw invoice names (rate limited)."""
    pending = sum(1 for i in session.exec(select(MediaItem)).all() if enrich.needs_enrich(i, refresh_meta=refresh_meta))
    background.add_task(enrich.enrich_missing_in_background, refresh_meta=refresh_meta)
    return {"status": "started", "pending": pending}


@router.post("/{item_id}/enrich")
def enrich_media(item_id: uuid.UUID, session: Session = Depends(get_session)):
    _get_item(session, item_id)
    return enrich.enrich_item(session, item_id)


@router.post("/{item_id}/contents", response_model=MediaItemRead)
def fill_contents(item_id: uuid.UUID, session: Session = Depends(get_session)):
    """List the films of a box set from TMDB (all owned); uncheck the missing ones in the UI."""
    try:
        item = lookup_tmdb.fill_contents(session, item_id)
    except NoKey:
        raise HTTPException(status_code=400, detail="Set a TMDB key under Settings first.") from None
    if not item:
        raise HTTPException(status_code=404, detail="No TMDB collection found for this title.")
    return item


@router.get("/{item_id}/cover-search", response_model=List[CoverCandidate])
def cover_search(item_id: uuid.UUID, q: str = Query(..., min_length=1), session: Session = Depends(get_session)):
    """Cover candidates for a title the automatic lookup missed; the owner picks one."""
    item = _get_item(session, item_id)
    try:
        return covers.search_covers(session, item, q)
    except NoKey as exc:
        raise HTTPException(status_code=400, detail=f"Set the {exc} key under Settings first.") from None
    except Exception as exc:  # a lookup site that is down must not look like "nothing found"
        raise HTTPException(status_code=502, detail=f"Search failed: {type(exc).__name__}") from None


@router.post("/{item_id}/cover", response_model=MediaItem)
def cover_pick(item_id: uuid.UUID, pick: CoverPick, session: Session = Depends(get_session)):
    item = _get_item(session, item_id)
    try:
        return covers.pick_cover(session, item, pick.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Download failed: {type(exc).__name__}") from None


@router.post("/{item_id}/cover/upload", response_model=MediaItem)
def cover_upload(item_id: uuid.UUID, file: UploadFile = File(...), session: Session = Depends(get_session)):
    item = _get_item(session, item_id)
    ext = ALLOWED_IMAGE_TYPES.get(file.content_type or "")
    if not ext:
        raise HTTPException(status_code=400, detail="Use a JPEG, PNG or WebP image.")
    try:
        return covers.upload_cover(session, item, file.file.read(covers.MAX_COVER_BYTES + 1), ext)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/{item_id}", response_model=MediaItem)
def get_media(item_id: uuid.UUID, session: Session = Depends(get_session)):
    return _get_item(session, item_id)


@router.get("/{item_id}/sources", response_model=List[ItemSource])
def list_media_sources(item_id: uuid.UUID, session: Session = Depends(get_session)):
    _get_item(session, item_id)
    return list(
        session.exec(
            select(ItemSource).where(ItemSource.item_id == item_id).order_by(ItemSource.created_at.desc())
        ).all()
    )


@router.post("/", response_model=MediaCreateResponse)
def create_media(
    payload: MediaCreate,
    background: BackgroundTasks,
    force: bool = Query(default=False),
    session: Session = Depends(get_session),
):
    if not payload.title or not payload.title.strip():
        raise HTTPException(status_code=400, detail="Title is required")

    try:
        item, merged, reason = find_or_merge(
            session,
            title=payload.title,
            platform=payload.platform,
            media_type=payload.media_type,
            year=payload.year,
            purchase_price=payload.purchase_price,
            current_value=payload.current_value,
            purchase_date=payload.purchase_date,
            store=payload.store,
            location_id=payload.location_id,
            barcode=payload.barcode,
            image_url=payload.image_url,
            source=payload.source or "manual",
            external_ref=payload.external_ref,
            receipt_url=payload.receipt_url,
            edition=payload.edition,
            completeness=payload.completeness,
            creator=payload.creator,
            account=payload.account,
            force=force or payload.force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if enrich.needs_enrich(item):
        background.add_task(enrich.enrich_in_background, item.id)

    base = MediaItemRead.model_validate(item)
    return MediaCreateResponse(
        **base.model_dump(),
        merged=merged,
        item_id=item.id,
        match_reason=reason,
    )


@router.put("/{item_id}", response_model=MediaItem)
def update_media(
    item_id: uuid.UUID,
    updated: MediaUpdate,
    session: Session = Depends(get_session),
):
    item = _get_item(session, item_id)

    item_data = updated.model_dump(exclude_unset=True)
    if "title" in item_data:
        if not (item_data["title"] or "").strip():
            raise HTTPException(status_code=400, detail="Title is required")
        item_data["title"] = item_data["title"].strip()
    # The edit form always sends the title: only a different one is a person's choice.
    title_changed = "title" in item_data and item_data["title"] != item.title
    for key, value in item_data.items():
        if key == "media_type":
            value = normalize_media_type(value)
        elif key == "platform":
            value = canonical_platform((value or "").strip() or None)
        setattr(item, key, value)
    if "title" in item_data:
        item.normalized_title = normalize_title(item.title)
    if title_changed:  # a person chose this title: the cover lookup must not rename it again (it renames imports)
        item.source = "manual"
    item.updated_at = datetime.now(timezone.utc)

    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.delete("/{item_id}")
def delete_media(item_id: uuid.UUID, session: Session = Depends(get_session)):
    item = _get_item(session, item_id)
    # A picked or uploaded cover has a versioned name (<id>-<time>.<ext>), so take the name from the item.
    name = (
        (item.image_url or "").removeprefix(covers.COVER_PREFIX)
        if (item.image_url or "").startswith(covers.COVER_PREFIX)
        else f"{item_id}.jpg"
    )
    cover_path = os.path.join(covers.UPLOAD_DIR, "covers", os.path.basename(name))
    session.delete(item)
    session.commit()
    try:
        os.remove(cover_path)
    except OSError:
        pass
    covers.sweep_uploads(session)
    return {"status": "ok", "message": "Item deleted"}


# Plain `def`: the vision call blocks for seconds, and FastAPI runs sync routes in a thread pool.
# As `async def` it froze every other request until the model answered.
@router.post("/snap", response_model=SnapBatchResponse)
def snap_and_add(
    file: UploadFile = File(...),
    save_image: bool = Form(False),
    force: bool = Form(False),
    digital: bool = Form(False),
    account: Optional[str] = Form(None),
    session: Session = Depends(get_session),
):
    """
    Takes an uploaded image file, processes it through AI to parse details,
    optionally stores the file, checks each found item for duplicates via
    find_or_merge(dry_run=True), and returns pre-populated items for UI confirmation.
    """
    ext = ALLOWED_IMAGE_TYPES.get(file.content_type or "")
    if not ext:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type '{file.content_type}'. Supported: JPEG, PNG, WebP.",
        )

    contents = file.file.read()
    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large. Maximum size is 10MB.")

    try:
        model_name, api_key, api_base = vision_config(session.get(AppSettings, 1))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    try:
        ai_results = parse_media_image(
            image_bytes=contents,
            ai_provider=model_name,
            api_key=api_key,
            api_base=api_base,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e

    # A shelf photo is not the cover of each item: store it only for a single item,
    # so enrichment can still fetch real covers for the others.
    item_image = None
    if save_image and len(ai_results) == 1:
        filename = f"{uuid.uuid4().hex}.{ext}"
        os.makedirs(covers.UPLOAD_DIR, exist_ok=True)
        with open(os.path.join(covers.UPLOAD_DIR, filename), "wb") as f:
            f.write(contents)
        item_image = f"/uploads/{filename}"
    return _preview_items(session, ai_results, item_image, force, digital, account)


def _preview_items(
    session: Session,
    ai_results,
    item_image: Optional[str],
    force: bool,
    digital: bool = False,
    account: Optional[str] = None,
) -> SnapBatchResponse:
    """Dry-run each found item through find_or_merge so the UI can flag what you already own.
    digital: a library screenshot; the items are digital copies on `account`."""
    completeness = "digital" if digital else None
    account = ((account or "").strip() or None) if digital else None
    previews: List[SnapResponse] = []
    for ai_result in ai_results:
        canonical_type = normalize_media_type(ai_result.estimated_category) or "Games"
        matched_or_preview, merged, reason = find_or_merge(
            session,
            title=ai_result.title,
            platform=ai_result.platform,
            media_type=canonical_type,
            year=ai_result.year,
            barcode=ai_result.barcode,
            image_url=item_image,
            source="snap",
            completeness=completeness,
            creator=ai_result.creator,
            account=account,
            force=force,
            dry_run=True,
        )
        previews.append(
            SnapResponse(
                title=ai_result.title,
                platform=ai_result.platform,
                media_type=canonical_type,
                year=ai_result.year,
                barcode=ai_result.barcode,
                image_url=item_image,
                source="snap",
                already_in_collection=merged,
                merged=merged,
                item_id=matched_or_preview.id if merged else None,
                match_reason=reason,
                existing_item=MediaItemRead.model_validate(matched_or_preview) if merged else None,
                completeness=completeness,
                creator=ai_result.creator,
                account=account,
            )
        )

    return SnapBatchResponse(**previews[0].model_dump(), items=previews)


@router.get("/snap/prompt")
def snap_prompt():
    """The Snap prompt, to paste with a photo into the Gemini or Claude app."""
    return {"prompt": SNAP_PROMPT}


@router.post("/snap/preview", response_model=SnapBatchResponse)
def snap_preview(body: SnapPaste, session: Session = Depends(get_session)):
    """Same review list as /snap, from an answer pasted from an external AI app."""
    if len(body.text) > 200_000:
        raise HTTPException(status_code=400, detail="Answer too long.")
    try:
        results = parse_snap_json(body.text)
    except (ValueError, TypeError) as e:  # json errors are ValueErrors; pydantic too
        raise HTTPException(status_code=400, detail=f"Could not read the pasted answer: {e}") from e
    return _preview_items(session, results, None, False, body.digital, body.account)
