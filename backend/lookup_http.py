"""HTTP plumbing shared by the cover lookups: per-host throttle, 429/503 retry, the client, API keys."""

import logging
import os
import threading
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

import httpx

from models import AppSettings

logger = logging.getLogger("media_tracker.enrich")
if not logger.handlers:  # uvicorn leaves app loggers unconfigured; make INFO lines visible in docker logs
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(levelname)s [enrich] %(message)s"))
    logger.addHandler(_h)
    logger.setLevel(logging.INFO)
    logger.propagate = False

# Generic app name, no personal data (MusicBrainz requires a descriptive User-Agent).
USER_AGENT = "media-overview/1.0 (self-hosted media collection tracker)"
# Minimum seconds between calls per host (IGDB 4/s, MusicBrainz 1/s).
MIN_INTERVAL = {
    "api.igdb.com": 0.26,
    "musicbrainz.org": 1.1,
    "coverartarchive.org": 0.3,
    "api.themoviedb.org": 0.1,
    "openlibrary.org": 0.3,
    "covers.openlibrary.org": 0.3,
    "itunes.apple.com": 1.2,
    "jsru.kb.nl": 0.3,
    "cover.biblion.nl": 0.3,
    "api.scryfall.com": 0.1,  # Scryfall asks for 50-100 ms between requests
}

RETRIES = 3

_warned: set = set()
_throttle_lock = threading.Lock()
_last_call: Dict[str, float] = {}


def _warn_once(key: str, msg: str) -> None:
    if key not in _warned:
        _warned.add(key)
        logger.warning(msg)


def _throttle(host: str) -> None:
    gap = MIN_INTERVAL.get(host, 0)
    if not gap:
        return
    with _throttle_lock:
        wait = _last_call.get(host, 0) + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call[host] = time.monotonic()


def _request(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    stream: bool = False,
    follow_redirects: Any = httpx.USE_CLIENT_DEFAULT,
    **kw,
) -> httpx.Response:
    """One throttled request. With stream=True the body is not read yet and the caller closes the response."""
    host = httpx.URL(url).host
    # Public APIs rate-limit; back off 2, 4, 8 s (or Retry-After, at most 10 s). One retry was not enough for
    # MusicBrainz: 11 albums failed on a 503 between 25 and 28 Nov 2026.
    for attempt in range(RETRIES + 1):
        _throttle(host)
        r = client.send(client.build_request(method, url, **kw), stream=stream, follow_redirects=follow_redirects)
        if r.status_code not in (429, 503) or attempt == RETRIES:
            break
        r.close()
        try:
            wait = float(r.headers.get("retry-after") or 0)
        except ValueError:
            wait = 0
        time.sleep(min(wait or 2 ** (attempt + 1), 10))
    return r


def new_client() -> httpx.Client:
    return httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": USER_AGENT})


@contextmanager
def _client_for(client: Optional[httpx.Client]) -> Iterator[httpx.Client]:
    """The caller's client as is, or a new one that is closed afterwards."""
    if client is not None:
        yield client
        return
    with new_client() as own:
        yield own


class Keys:
    """API keys: app settings first, env var as fallback."""

    def __init__(self, settings: Optional[AppSettings]):
        def pick(attr: str, env: str) -> str:
            return ((getattr(settings, attr, None) if settings else None) or os.environ.get(env, "") or "").strip()

        self.tmdb = pick("tmdb_api_key", "TMDB_API_KEY")
        self.igdb_id = pick("igdb_client_id", "IGDB_CLIENT_ID")
        self.igdb_secret = pick("igdb_client_secret", "IGDB_CLIENT_SECRET")


class NoKey(Exception):
    pass


def _unquoted(text: str) -> str:
    """Double quotes would end the quoted search term in IGDB and MusicBrainz queries."""
    return text.replace('"', " ")
