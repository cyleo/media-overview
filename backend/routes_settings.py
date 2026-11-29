from fastapi import APIRouter, Depends
from sqlmodel import Session

from database import get_session
from models import AppSettings

router = APIRouter(prefix="/api/settings", tags=["settings"])

# Keys are write-only: the API returns "••••" plus the last 4 characters, and a client that
# sends such a masked value back (an unchanged form field) keeps the stored key.
SECRET_FIELDS = ("gemini_api_key", "openrouter_api_key", "litellm_api_key", "tmdb_api_key", "igdb_client_secret")
PLAIN_FIELDS = (
    "litellm_base_url",
    "litellm_model",
    "ai_provider",
    "ollama_base_url",
    "ollama_model",
    "google_sheet_url",
    "igdb_client_id",
)
MASK = "••••"
# A key belongs to the host it was entered for: a new base URL without a new key clears the stored one,
# so the old key is never sent to the new host.
KEY_OF_BASE_URL = {"litellm_base_url": "litellm_api_key"}


def _blank(value):
    return (value or "").strip() or None


def _masked(settings: AppSettings) -> AppSettings:
    shown = settings.model_copy()
    for field in SECRET_FIELDS:
        value = getattr(settings, field)
        if value:
            setattr(shown, field, MASK + (value[-4:] if len(value) > 8 else ""))
    return shown


@router.get("/", response_model=AppSettings)
def get_settings(session: Session = Depends(get_session)):
    settings = session.get(AppSettings, 1)
    if not settings:
        settings = AppSettings(id=1)
        session.add(settings)
        session.commit()
        session.refresh(settings)
    return _masked(settings)


@router.post("/", response_model=AppSettings)
def update_settings(new_settings: AppSettings, session: Session = Depends(get_session)):
    settings = session.get(AppSettings, 1) or AppSettings(id=1)
    sent = new_settings.model_fields_set

    for base_field, key_field in KEY_OF_BASE_URL.items():
        if base_field in sent and _blank(getattr(new_settings, base_field)) != _blank(getattr(settings, base_field)):
            setattr(settings, key_field, None)  # a new key sent with it is stored by the loop below

    for field in SECRET_FIELDS:
        if field in sent:
            value = (getattr(new_settings, field) or "").strip()
            if not value.startswith(MASK):
                setattr(settings, field, value or None)

    for field in PLAIN_FIELDS:
        if field in sent:
            val = getattr(new_settings, field)
            if field == "igdb_client_id" and isinstance(val, str):
                val = val.strip() or None
            setattr(settings, field, val)

    if "currency_symbol" in sent:
        settings.currency_symbol = new_settings.currency_symbol or "€"

    session.add(settings)
    session.commit()
    session.refresh(settings)
    return _masked(settings)
