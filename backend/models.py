import uuid
from datetime import datetime, timezone
from typing import Annotated, List, Literal, Optional
from urllib.parse import urlparse

from pydantic import AfterValidator, ConfigDict
from sqlalchemy import JSON, CheckConstraint, Column
from sqlmodel import Field, Relationship, SQLModel

ALLOWED_SOURCES = ("paperless", "snap", "manual", "gemini", "sheets")
# What is in the box; drives the value of a physical copy.
Completeness = Literal["sealed", "complete", "loose", "digital"]


def _http_url(value: Optional[str]) -> Optional[str]:
    """Links the UI opens: only http(s), so no javascript: or file: link can be stored. Empty means none."""
    if value and value.strip() and urlparse(value.strip()).scheme.lower() not in ("http", "https"):
        raise ValueError("must be an http(s) URL")
    return value


# For request models only: a read model with it would fail on a value stored before the check existed.
HttpLink = Annotated[Optional[str], AfterValidator(_http_url)]


class Location(SQLModel, table=True):
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(index=True)


class MediaItem(SQLModel, table=True):
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    title: str = Field(index=True)
    normalized_title: Optional[str] = Field(default=None, index=True)
    platform: Optional[str] = Field(default=None, index=True)
    media_type: Optional[str] = Field(default=None, index=True)
    year: Optional[int] = None
    purchase_price: Optional[float] = None
    current_value: Optional[float] = None
    purchase_date: Optional[datetime] = None
    store: Optional[str] = None
    location_id: Optional[uuid.UUID] = Field(default=None, foreign_key="location.id")
    barcode: Optional[str] = Field(default=None, index=True)
    image_url: Optional[str] = None
    edition: Optional[str] = None
    completeness: Optional[str] = None
    # Author (Books) or artist (Music); keeps short titles like "Sweet" or "Discovery" unambiguous.
    creator: Optional[str] = None
    # Critic/community score (0-100, e.g. IGDB aggregated_rating or TMDB vote_average * 10) and synopsis.
    rating: Optional[int] = None
    summary: Optional[str] = None
    external_url: Optional[str] = None
    # Digital copies: the store account they are tied to (e.g. a PSN or Nintendo account name).
    account: Optional[str] = None
    # Box sets: the films of the series, each {"title", "year", "owned"}; owned=False = not in this box.
    contents: Optional[List[dict]] = Field(default=None, sa_column=Column(JSON))
    source: Optional[str] = Field(default="manual")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    sources: List["ItemSource"] = Relationship(
        back_populates="item",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class ItemSource(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint(
            "source IN ('paperless', 'snap', 'manual', 'gemini', 'sheets')",
            name="ck_itemsource_source",
        ),
    )

    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    item_id: uuid.UUID = Field(foreign_key="mediaitem.id", index=True, nullable=False)
    source: str = Field(index=True)
    external_ref: Optional[str] = Field(default=None, unique=True, index=True)
    receipt_url: Optional[str] = None
    # Original mail of the receipt: Gmail (by Message-ID) and Mail Archiver (keeps mails deleted in Gmail)
    mail_url: Optional[str] = None
    mail_archive_url: Optional[str] = None
    purchase_date: Optional[datetime] = None
    purchase_price: Optional[float] = None
    store: Optional[str] = None
    image_url: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    item: Optional[MediaItem] = Relationship(back_populates="sources")


class MediaFields(SQLModel):
    """What a client may send for an item; shared by create, update and read."""

    model_config = ConfigDict(extra="ignore")

    platform: Optional[str] = None
    media_type: Optional[str] = None
    year: Optional[int] = None
    purchase_price: Optional[float] = None
    current_value: Optional[float] = None
    purchase_date: Optional[datetime] = None
    store: Optional[str] = None
    location_id: Optional[uuid.UUID] = None
    barcode: Optional[str] = None
    image_url: Optional[str] = None
    edition: Optional[str] = None
    completeness: Optional[Completeness] = None
    creator: Optional[str] = None
    account: Optional[str] = None


class MediaCreate(MediaFields):
    title: str
    source: Optional[str] = "manual"
    external_ref: Optional[str] = None
    receipt_url: HttpLink = None
    force: bool = False


class ContentEntry(SQLModel):
    title: str
    year: Optional[int] = None
    owned: bool = True


class LookupFields(SQLModel):
    """Filled by the cover lookup; editable afterwards."""

    rating: Optional[int] = None
    summary: Optional[str] = None
    external_url: Optional[str] = None
    contents: Optional[List[ContentEntry]] = None


class CoverCandidate(SQLModel):
    """One result of the manual cover search; posted back (with use_title) to pick it."""

    title: str
    image_url: str
    year: Optional[int] = None
    creator: Optional[str] = None
    external_url: Optional[str] = None
    rating: Optional[int] = None
    summary: Optional[str] = None
    source: Optional[str] = None


class CoverPick(CoverCandidate):
    use_title: bool = False
    external_url: HttpLink = None


class MediaUpdate(MediaFields, LookupFields):
    title: Optional[str] = None
    source: Optional[str] = None
    external_url: HttpLink = None


class MediaItemRead(MediaFields, LookupFields):
    id: uuid.UUID
    title: str
    normalized_title: Optional[str] = None
    completeness: Optional[str] = None  # stored text: read back as is, even a value older code wrote
    source: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class LocationCreate(SQLModel):
    name: str


class MediaCreateResponse(MediaItemRead):
    merged: bool = False
    item_id: uuid.UUID
    match_reason: Optional[str] = None


class SnapResponse(SQLModel):
    title: str
    platform: Optional[str] = None
    media_type: Optional[str] = None
    year: Optional[int] = None
    barcode: Optional[str] = None
    image_url: Optional[str] = None
    source: str = "snap"
    already_in_collection: bool = False
    merged: bool = False
    item_id: Optional[uuid.UUID] = None
    match_reason: Optional[str] = None
    existing_item: Optional[MediaItemRead] = None
    completeness: Optional[str] = None
    creator: Optional[str] = None
    rating: Optional[int] = None
    summary: Optional[str] = None
    external_url: Optional[str] = None
    account: Optional[str] = None


class SnapBatchResponse(SnapResponse):
    """The first item at top level (older clients), plus every item found in the photo."""

    items: List[SnapResponse] = []


class SnapPaste(SQLModel):
    """An answer pasted from an external AI app (Gemini/Claude) after using the Snap prompt."""

    text: str
    digital: bool = False
    account: Optional[str] = None


class AppSettings(SQLModel, table=True):
    id: Optional[int] = Field(default=1, primary_key=True)
    gemini_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    litellm_api_key: Optional[str] = None
    # New installs: Gemini needs only a key. A proxy or Ollama URL is install-specific, so it has no default.
    litellm_base_url: Optional[str] = None
    litellm_model: Optional[str] = None  # empty: ai_service.DEFAULT_MODELS["litellm"]
    ai_provider: str = Field(default="gemini")
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = Field(default="llava")
    currency_symbol: str = Field(default="€")
    google_sheet_url: Optional[str] = None
    tmdb_api_key: Optional[str] = None
    igdb_client_id: Optional[str] = None
    igdb_client_secret: Optional[str] = None
