import base64
import json
import logging
import os
from typing import List, Optional

from litellm import completion
from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)

# Vision model for Snap per provider; SNAP_MODEL overrides the Gemini model name.
SNAP_MODEL = os.environ.get("SNAP_MODEL", "gemini-3.8-flash")
DEFAULT_MODELS = {
    "gemini": f"gemini/{SNAP_MODEL}",
    "openrouter": f"openrouter/google/{SNAP_MODEL}",
    "litellm": f"gemini/{SNAP_MODEL}",  # any model name or alias your LiteLLM proxy knows
    "ollama": "llava",
}


class SnapResult(BaseModel):
    title: str = Field(description="The primary name or title of the media piece")
    creator: Optional[str] = Field(default=None, description="The author (for Books) or artist (for Music), if legible")
    platform: Optional[str] = Field(
        default=None, description="The platform, format, or console (e.g. Nintendo Switch, 4K UHD Blu-ray, Paperback)"
    )
    year: Optional[int] = Field(default=None, description="The suspected release year")
    barcode: Optional[str] = Field(default=None, description="The UPC or ISBN barcode, if legible")
    estimated_category: str = Field(default="Games", description="One of: Games, Movies, Music, Books, Collectibles")


# Shared by the built-in Snap call and the copy-paste flow for an external AI app (Gemini/Claude).
SNAP_PROMPT = (
    "Analyze this image of physical media (Game, Blu-ray, Book, CD, Vinyl, trading card, etc). "
    "It may show one item or many (a shelf, a stack, several cards). "
    'Return a JSON object {"items": [...]} with one entry per distinct physical item you can read, '
    "in the order they appear (left to right, top to bottom). Each entry contains: "
    "'title' (string, the official product title, without author/artist prefixed and not the raw spine text), "
    "'creator' (string or null; the author for Books or artist for Music, null for other categories), "
    "'platform' (string or null; the format such as Blu-ray, 4K UHD Blu-ray, DVD, PS5, Nintendo Switch, Paperback), "
    "'year' (integer or null), 'barcode' (string or null), and "
    "'estimated_category' (one of: Games, Movies, Music, Books, Collectibles; trading cards are Collectibles). "
    "A box set is one item. Skip items whose title you cannot read. Only return valid JSON."
)


# provider -> (name in messages, settings field with the key, env fallback, settings field with the base URL).
# No default URL: a proxy or Ollama address is specific to each install ("localhost" is the container itself).
_PROVIDERS = {
    "gemini": ("Gemini", "gemini_api_key", "GEMINI_API_KEY", None),
    "openrouter": ("OpenRouter", "openrouter_api_key", "OPENROUTER_API_KEY", None),
    "litellm": ("LiteLLM", "litellm_api_key", "LITELLM_API_KEY", "litellm_base_url"),
    "ollama": ("Ollama", None, None, "ollama_base_url"),
}


def vision_config(settings) -> tuple[str, str, Optional[str]]:
    """(model, api key, api base) for the provider chosen in Settings. Raises ValueError without a key or URL."""
    provider = getattr(settings, "ai_provider", None) or "gemini"
    if provider not in _PROVIDERS:
        provider = "gemini"
    label, key_field, key_env, base_field = _PROVIDERS[provider]
    key = (getattr(settings, key_field, None) or os.environ.get(key_env, "")) if key_field else ""
    if key_field and not key:
        raise ValueError(
            f"No API key for the AI provider {label}. Set it under Settings > AI provider, "
            f"or in {key_env} on the backend."
        )
    base = getattr(settings, base_field, None) if base_field else None
    if base_field and not base:
        raise ValueError(f"No base URL for the AI provider {label}. Set it under Settings > AI provider.")
    model = DEFAULT_MODELS[provider]
    if provider == "litellm":  # the proxy speaks the OpenAI API, whatever model sits behind the name
        name = getattr(settings, "litellm_model", None) or model
        model = name if name.startswith("openai/") else f"openai/{name}"
    elif provider == "ollama":
        model = f"ollama/{getattr(settings, 'ollama_model', None) or model}"
    return model, key, base


def _snap_row(row: dict) -> Optional[SnapResult]:
    """One item; a bad optional field ("year": "199x") is dropped, not the row (or the whole answer)."""
    try:
        return SnapResult(**row)
    except ValidationError as exc:
        bad = {e["loc"][0] for e in exc.errors() if e["loc"]}
        if "title" in bad:
            return None
        try:
            return SnapResult(**{k: v for k, v in row.items() if k not in bad})
        except ValidationError:
            return None


def parse_snap_json(text: str) -> List[SnapResult]:
    """Items from an AI answer: {"items": [...]}, a bare list or one object, also inside
    ```json fences or chat prose around it (as the Gemini/Claude apps answer)."""
    starts = [k for k in (text.find("{"), text.find("[")) if k >= 0]
    if not starts:
        raise ValueError("no JSON found in the answer")
    data, _ = json.JSONDecoder().raw_decode(text, min(starts))  # ignores chat text after it, e.g. "[1]"
    rows = data.get("items", [data]) if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("'items' is not a list")
    results = [r for r in (_snap_row(row) for row in rows if isinstance(row, dict) and row.get("title")) if r]
    if not results:
        raise ValueError("no readable item in the answer")
    return results


def parse_media_image(
    image_bytes: bytes, ai_provider: str = DEFAULT_MODELS["gemini"], api_key: str = "", api_base: Optional[str] = None
) -> List[SnapResult]:
    """
    Sends the image to an AI vision model and returns every media item it can see:
    one entry for a single cover, one per spine for a shelf photo.
    """
    base64_image = base64.b64encode(image_bytes).decode("utf-8")
    image_url = f"data:image/jpeg;base64,{base64_image}"

    logger.info(f"Routing AI request to {ai_provider}...")

    completion_kwargs = {
        "model": ai_provider,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": SNAP_PROMPT},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            }
        ],
        "response_format": {"type": "json_object"},
        # Reading spines needs little reasoning. Default thinking took 83 s on a ~20-item shelf
        # and the phone gave up (nginx 499); "low" read the same 14-item shelf in 6 s instead of 11 s.
        "reasoning_effort": "low",
        "allowed_openai_params": ["reasoning_effort"],  # pass it through the openai/ route to LiteLLM
        "drop_params": True,  # providers without the param (e.g. ollama) just ignore it
    }

    if api_key:
        completion_kwargs["api_key"] = api_key
    if api_base:
        completion_kwargs["api_base"] = api_base

    try:
        response = completion(**completion_kwargs)
        return parse_snap_json(response.choices[0].message.content or "")
    except Exception as e:
        logger.error(f"Failed to parse AI output: {e}", exc_info=True)
        raise ValueError(f"AI image parsing failed: {e}") from e
