"""Fixes from the code review of 2026-11-29: non-Latin titles, edits, settings, input checks, MCP."""

import threading
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from ai_service import parse_snap_json
from dedupe import find_or_merge, normalize_title
from models import AppSettings, ItemSource, Location, MediaItem

HOOK = {"X-Webhook-Token": "secret-webhook-token"}


@pytest.fixture
def hook_token(monkeypatch):
    monkeypatch.setenv("WEBHOOK_TOKEN", "secret-webhook-token")


def _mcp_call(client: TestClient, name: str, arguments: dict) -> dict:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    return client.post("/mcp", json=body).json()["result"]


def test_non_latin_titles_keep_their_letters(session: Session):
    assert normalize_title("Ведьмак 3") == "ведьмак 3"
    assert normalize_title("ゼルダの伝説 (Switch)") == "セルタの伝説"  # marks go, like accents: "ゼ" -> "セ"
    assert normalize_title("Pokémon: Let's Go & Friends_Edition") == "pokemon let s go and friends edition"
    witcher, _, _ = find_or_merge(session, title="Ведьмак 3", platform="PS4", media_type="Games")
    metro, merged, _ = find_or_merge(session, title="Метро 3", platform="PS4", media_type="Games")
    assert not merged and metro.id != witcher.id  # both used to normalize to "3" and merge
    first, _, _ = find_or_merge(session, title="ゼルダの伝説", platform="Switch", media_type="Games")
    again, merged, _ = find_or_merge(session, title="ゼルダの伝説", platform="Switch", media_type="Games")
    assert merged and again.id == first.id  # normalized to "", it matched nothing and became a duplicate


def test_editing_without_a_title_change_keeps_the_source(client: TestClient, session: Session):
    item, _, _ = find_or_merge(session, title="Halo Infinite", platform="Xbox Series X", source="paperless")
    client.put(f"/api/media/{item.id}", json={"title": " Halo Infinite ", "store": "Bol"})  # the edit form
    session.refresh(item)
    assert item.source == "paperless" and item.store == "Bol"
    client.put(f"/api/media/{item.id}", json={"title": "Halo: Infinite"})
    session.refresh(item)
    assert item.source == "manual" and item.normalized_title == "halo infinite"


def test_webhook_with_an_unknown_source_is_a_422(client: TestClient, session: Session, hook_token):
    res = client.post(
        "/api/sync/webhook", json={"title": "Doom", "source": "telegram", "location": "Attic"}, headers=HOOK
    )
    assert res.status_code == 422 and "Unsupported source" in res.json()["detail"]
    assert not session.exec(select(Location)).all()  # nothing created for the rejected request


def test_mcp_add_media_takes_numbers_for_text_arguments(client: TestClient, session: Session):
    result = _mcp_call(client, "add_media", {"title": 1942, "barcode": 8712345678906, "store": 7, "platform": 5})
    assert not result["isError"], result
    item = session.exec(select(MediaItem)).one()
    assert (item.title, item.barcode, item.store) == ("1942", "8712345678906", "7")
    found = _mcp_call(client, "search_media", {"q": 1942})
    assert '"count": 1' in found["content"][0]["text"]


def test_mcp_tools_run_off_the_event_loop(client: TestClient):
    seen = []

    def record(*args, **kwargs):
        seen.append(threading.current_thread().name)
        return {"content": [], "isError": False}

    with patch("routes_mcp._handle_search_media", record):
        _mcp_call(client, "search_media", {})
    assert seen and seen[0].startswith("AnyIO worker thread"), seen


def test_snap_answer_keeps_rows_with_one_bad_field():
    text = (
        '{"items": [{"title": "Myst", "year": "199x", "platform": "PC"},'
        ' {"title": "Riven", "year": 1997, "barcode": 123},'
        ' {"title": ["not", "a", "title"]},'
        ' {"title": "Obduction"}]}'
    )
    rows = parse_snap_json(text)
    assert [(r.title, r.year, r.platform, r.barcode) for r in rows] == [
        ("Myst", None, "PC", None),
        ("Riven", 1997, None, None),
        ("Obduction", None, None, None),
    ]


def test_a_new_base_url_drops_the_stored_key(client: TestClient, session: Session):
    form = {"ai_provider": "litellm", "litellm_base_url": "http://litellm:4000", "litellm_api_key": "sk-old-key-1234"}
    masked = client.post("/api/settings/", json=form).json()["litellm_api_key"]
    client.post("/api/settings/", json={**form, "litellm_api_key": masked, "currency_symbol": "$"})  # unchanged form
    session.expire_all()
    assert session.get(AppSettings, 1).litellm_api_key == "sk-old-key-1234"

    client.post("/api/settings/", json={**form, "litellm_api_key": masked, "litellm_base_url": "https://other.host"})
    session.expire_all()
    assert session.get(AppSettings, 1).litellm_api_key is None  # never sent to the new host

    client.post("/api/settings/", json={**form, "litellm_api_key": "sk-new-key-5678", "litellm_base_url": "http://b"})
    session.expire_all()
    assert session.get(AppSettings, 1).litellm_api_key == "sk-new-key-5678"


def test_new_install_defaults_need_no_homelab(client: TestClient):
    settings = client.get("/api/settings/").json()
    assert settings["ai_provider"] == "gemini"
    assert settings["litellm_base_url"] is None and settings["ollama_base_url"] is None


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "file:///etc/passwd", "ftp://x/y"])
def test_links_must_be_http(client: TestClient, session: Session, hook_token, bad):
    item, _, _ = find_or_merge(session, title="Celeste", platform="PC")
    assert client.put(f"/api/media/{item.id}", json={"external_url": bad}).status_code == 422
    assert client.post("/api/media/", json={"title": "Celeste", "receipt_url": bad}).status_code == 422
    for field in ("receipt_url", "mail_url", "mail_archive_url"):
        res = client.post("/api/sync/webhook", json={"title": "Celeste", field: bad}, headers=HOOK)
        assert res.status_code == 422, field
    pick = {"title": "Celeste", "image_url": "https://images.igdb.com/c.jpg", "external_url": bad}
    assert client.post(f"/api/media/{item.id}/cover", json=pick).status_code == 422


def test_http_links_and_empty_values_are_accepted(client: TestClient, session: Session, hook_token):
    item, _, _ = find_or_merge(session, title="Celeste", platform="PC")
    assert client.put(f"/api/media/{item.id}", json={"external_url": "https://www.igdb.com/games/celeste"}).is_success
    assert client.put(f"/api/media/{item.id}", json={"external_url": ""}).is_success
    payload = {
        "title": "Hades",
        "receipt_url": "HTTPS://paperless.example/d/1",
        "mail_url": "",
        "mail_archive_url": None,
    }
    assert client.post("/api/sync/webhook", json=payload, headers=HOOK).is_success
    assert session.exec(select(ItemSource).where(ItemSource.receipt_url == payload["receipt_url"])).one()
