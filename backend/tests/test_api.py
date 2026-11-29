import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from ai_service import SnapResult
from dedupe import titles_match
from models import AppSettings, ItemSource, MediaItem


def test_read_root(client: TestClient):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_settings_flow(client: TestClient, session: Session):
    res = client.get("/api/settings/")
    assert res.status_code == 200
    assert res.json()["currency_symbol"] == "€"

    payload = {
        "ai_provider": "gemini",
        "gemini_api_key": "fake-gemini-key-123",
        "currency_symbol": "€",
        "google_sheet_url": "https://docs.google.com/spreadsheets/d/test12345/edit",
    }
    update_res = client.post("/api/settings/", json=payload)
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["gemini_api_key"] == "••••-123"  # write-only: never returned in full
    assert updated["google_sheet_url"] == "https://docs.google.com/spreadsheets/d/test12345/edit"

    # the settings form posts the masked value back unchanged: the stored key stays
    client.post("/api/settings/", json={**payload, "gemini_api_key": "••••-123"})
    session.expire_all()
    assert session.get(AppSettings, 1).gemini_api_key == "fake-gemini-key-123"
    client.post("/api/settings/", json={**payload, "gemini_api_key": "fake-gemini-key-999"})
    session.expire_all()
    assert session.get(AppSettings, 1).gemini_api_key == "fake-gemini-key-999"


def test_locations_crud(client: TestClient):
    res = client.get("/api/locations/")
    assert res.status_code == 200
    assert res.json() == []  # no seeded defaults

    new_loc = client.post("/api/locations/", json={"name": "Attic Box 2"})
    assert new_loc.status_code == 200
    loc_id = new_loc.json()["id"]

    del_res = client.delete(f"/api/locations/{loc_id}")
    assert del_res.status_code == 200
    assert client.get("/api/locations/").json() == []  # deleting the last one does not bring defaults back


def test_media_crud_and_analytics(client: TestClient):
    item1 = {
        "title": "The Legend of Zelda: Tears of the Kingdom",
        "platform": "Nintendo Switch",
        "media_type": "Games",
        "year": 2023,
        "purchase_price": 59.99,
        "current_value": 50.00,
        "store": "Nintendo eShop",
    }
    res1 = client.post("/api/media/", json=item1)
    assert res1.status_code == 200
    created1 = res1.json()
    assert created1["title"] == item1["title"]
    assert created1["merged"] is False
    item1_id = created1["id"]

    item2 = {
        "title": "Oppenheimer",
        "platform": "4K UHD Blu-ray",
        "media_type": "Movies",
        "year": 2023,
        "purchase_price": 24.99,
        "current_value": 24.99,
    }
    res2 = client.post("/api/media/", json=item2)
    assert res2.status_code == 200
    assert res2.json()["merged"] is False

    games_res = client.get("/api/media/?media_type=Games")
    assert games_res.status_code == 200
    assert len(games_res.json()) == 1

    search_res = client.get("/api/media/?q=Oppenheimer")
    assert search_res.status_code == 200
    assert len(search_res.json()) == 1

    update_res = client.put(f"/api/media/{item1_id}", json={"purchase_price": 49.99})
    assert update_res.status_code == 200
    assert update_res.json()["purchase_price"] == 49.99

    analytics_res = client.get("/api/analytics/")
    assert analytics_res.status_code == 200
    analytics = analytics_res.json()
    assert analytics["total_items"] == 2
    assert analytics["currency_symbol"] == "€"
    assert analytics["by_category"]["Games"] == 1
    assert analytics["by_category"]["Movies"] == 1

    del_res = client.delete(f"/api/media/{item1_id}")
    assert del_res.status_code == 200

    get_del = client.get(f"/api/media/{item1_id}")
    assert get_del.status_code == 404


def test_snap_file_validation(client: TestClient):
    files = {"file": ("test.txt", b"not an image", "text/plain")}
    res = client.post("/api/media/snap", files=files)
    assert res.status_code == 400
    assert "Invalid file type" in res.json()["detail"]


# ------------------------------------------------------------------
# Dedupe cases
# ------------------------------------------------------------------


def test_dedupe_same_external_ref_idempotent(client: TestClient, session: Session, monkeypatch):
    """Case 1: Same external_ref x2 -> 1 MediaItem and 1 ItemSource (updated)."""
    monkeypatch.setenv("WEBHOOK_TOKEN", "secret-webhook-token")
    headers = {"X-Webhook-Token": "secret-webhook-token"}

    payload1 = {
        "title": "Super Mario Odyssey",
        "platform": "Nintendo Switch",
        "media_type": "game",
        "external_ref": "paperless:101:0",
        "store": "Coolblue",
        "receipt_url": "https://paperless.example.com/documents/101/details",
    }
    r1 = client.post("/api/sync/webhook", json=payload1, headers=headers)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["merged"] is False

    # Second webhook with same external_ref fills missing purchase_price
    payload2 = {
        "title": "Super Mario Odyssey",
        "platform": "Nintendo Switch",
        "media_type": "game",
        "external_ref": "paperless:101:0",
        "purchase_price": 45.0,
        "store": "Coolblue",
    }
    r2 = client.post("/api/sync/webhook", json=payload2, headers=headers)
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["merged"] is True
    assert d2["item_id"] == d1["item_id"]

    items = session.exec(select(MediaItem)).all()
    sources = session.exec(select(ItemSource)).all()
    assert len(items) == 1
    assert len(sources) == 1
    assert items[0].purchase_price == 45.0
    assert items[0].media_type == "Games"
    assert sources[0].source == "paperless"


def test_dedupe_same_barcode_merges(client: TestClient, session: Session, monkeypatch):
    """Case 2: Same barcode across snap/manual and paperless -> 1 item, 2 sources."""
    monkeypatch.setenv("WEBHOOK_TOKEN", "secret-webhook-token")

    r1 = client.post(
        "/api/media/",
        json={
            "title": "Metroid Prime Remastered",
            "platform": "Nintendo Switch",
            "media_type": "Games",
            "barcode": "0045496479084",
            "source": "snap",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["merged"] is False

    r2 = client.post(
        "/api/sync/webhook",
        json={
            "title": "Metroid Prime Remastered - NSW",
            "platform": "Switch",
            "media_type": "game",
            "barcode": "0045496479084",
            "purchase_price": 34.99,
            "store": "MediaMarkt",
            "external_ref": "paperless:202:0",
            "receipt_url": "https://paperless.example.com/documents/202/details",
        },
        headers={"X-Webhook-Token": "secret-webhook-token"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["merged"] is True
    assert d2["item_id"] == r1.json()["id"]

    items = session.exec(select(MediaItem)).all()
    sources = session.exec(select(ItemSource)).all()
    assert len(items) == 1
    assert len(sources) == 2
    assert items[0].purchase_price == 34.99
    assert items[0].store == "MediaMarkt"


def test_dedupe_fuzzy_zelda_totk_merges_with_receipt(client: TestClient, session: Session, monkeypatch):
    """Case 3: 'Zelda TOTK' via photo + 'The Legend of Zelda: Tears of the Kingdom' via receipt on Switch -> 1 item."""
    monkeypatch.setenv("WEBHOOK_TOKEN", "secret-webhook-token")

    r1 = client.post(
        "/api/media/",
        json={
            "title": "Zelda TOTK",
            "platform": "Switch",
            "media_type": "Games",
            "source": "snap",
            "image_url": "/uploads/zelda.jpg",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["merged"] is False

    r2 = client.post(
        "/api/sync/webhook",
        json={
            "title": "The Legend of Zelda: Tears of the Kingdom",
            "platform": "Nintendo Switch",
            "media_type": "game",
            "purchase_price": 59.99,
            "store": "Bol.com",
            "external_ref": "paperless:303:0",
            "receipt_url": "https://paperless.example.com/documents/303/details",
        },
        headers={"X-Webhook-Token": "secret-webhook-token"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["merged"] is True
    assert d2["item_id"] == r1.json()["id"]

    items = session.exec(select(MediaItem)).all()
    sources = session.exec(select(ItemSource)).all()
    assert len(items) == 1
    assert len(sources) == 2
    assert items[0].purchase_price == 59.99
    assert items[0].store == "Bol.com"
    assert items[0].image_url == "/uploads/zelda.jpg"


def test_fuzzy_title_guards_and_editions():
    """Verify acronym matching works in both orders while sequels/subtitles stay separate."""
    assert titles_match("Zelda TOTK", "The Legend of Zelda: Tears of the Kingdom")
    assert titles_match("The Legend of Zelda: Tears of the Kingdom", "Zelda TOTK")
    assert titles_match("Elden Ring - Deluxe Edition", "Elden Ring")
    assert not titles_match("Zelda BOTW", "The Legend of Zelda: Tears of the Kingdom")
    assert not titles_match("Zelda", "The Legend of Zelda: Tears of the Kingdom")
    assert not titles_match("Spider-Man", "Spider-Man 2")
    assert not titles_match("Mario Kart 8", "Mario Kart World")
    assert not titles_match("Super Mario Galaxy", "Super Mario Odyssey")


def test_dedupe_same_title_different_platform_creates_two_items(client: TestClient, session: Session):
    """Case 4: Same title on different platform -> 2 items."""
    r1 = client.post(
        "/api/media/",
        json={"title": "Minecraft", "platform": "Nintendo Switch", "media_type": "Games"},
    )
    r2 = client.post(
        "/api/media/",
        json={"title": "Minecraft", "platform": "PlayStation 5", "media_type": "Games"},
    )
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["merged"] is False
    assert r2.json()["merged"] is False
    assert r1.json()["id"] != r2.json()["id"]
    assert len(session.exec(select(MediaItem)).all()) == 2


def test_dedupe_force_true_creates_second_copy(client: TestClient, session: Session):
    """Case 5: force=true intentionally adds a second copy."""
    payload = {"title": "Mario Kart 8 Deluxe", "platform": "Nintendo Switch", "media_type": "Games"}
    r1 = client.post("/api/media/", json=payload)
    assert r1.status_code == 200
    assert r1.json()["merged"] is False

    # Normal duplicate -> merged
    r_dup = client.post("/api/media/", json=payload)
    assert r_dup.status_code == 200
    assert r_dup.json()["merged"] is True
    assert r_dup.json()["item_id"] == r1.json()["id"]

    # force=true -> second item
    r2 = client.post("/api/media/", json={**payload, "force": True})
    assert r2.status_code == 200
    assert r2.json()["merged"] is False
    assert r2.json()["id"] != r1.json()["id"]
    assert len(session.exec(select(MediaItem)).all()) == 2


def test_webhook_requires_valid_token(client: TestClient, monkeypatch):
    """Case 6: Webhook without X-Webhook-Token or with wrong token -> 401."""
    monkeypatch.setenv("WEBHOOK_TOKEN", "expected-token")
    payload = {"title": "Hades", "platform": "Switch", "media_type": "Games"}

    r_missing = client.post("/api/sync/webhook", json=payload)
    assert r_missing.status_code == 401

    r_wrong = client.post(
        "/api/sync/webhook",
        json=payload,
        headers={"X-Webhook-Token": "wrong-token"},
    )
    assert r_wrong.status_code == 401

    r_ok = client.post(
        "/api/sync/webhook",
        json=payload,
        headers={"X-Webhook-Token": "expected-token"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "ok"


def test_snap_detects_existing_item_in_collection(client: TestClient, monkeypatch):
    """Snap preview returns already_in_collection=True + existing_item when a match exists."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    client.post("/api/settings/", json={"ai_provider": "gemini", "gemini_api_key": "test-key"})

    created = client.post(
        "/api/media/",
        json={
            "title": "The Legend of Zelda: Tears of the Kingdom",
            "platform": "Nintendo Switch",
            "media_type": "Games",
            "purchase_price": 59.99,
            "store": "Coolblue",
        },
    ).json()

    fake_ai = SnapResult(
        title="Zelda TOTK",
        platform="Switch",
        year=2023,
        barcode=None,
        estimated_category="Games",
    )
    with patch("routes_media.parse_media_image", return_value=[fake_ai]):
        res = client.post(
            "/api/media/snap",
            files={"file": ("cover.jpg", b"fake-jpeg-bytes", "image/jpeg")},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["already_in_collection"] is True
    assert body["item_id"] == created["id"]
    assert body["existing_item"]["title"] == "The Legend of Zelda: Tears of the Kingdom"


def test_mcp_add_and_search_dedupe(client: TestClient, session: Session):
    """MCP endpoint: initialize, tools/list, add_media x2 (1st created, 2nd merged), search_media."""
    import json

    init_res = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        },
    )
    assert init_res.status_code == 200
    assert init_res.json()["result"]["protocolVersion"] == "2025-03-26"

    notif_res = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert notif_res.status_code == 202

    tools_res = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert tools_res.status_code == 200
    tool_names = [t["name"] for t in tools_res.json()["result"]["tools"]]
    assert tool_names == ["add_media", "search_media"]

    call1 = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "add_media",
                "arguments": {"title": "Mario Kart World", "platform": "Switch 2", "media_type": "Games"},
            },
        },
    )
    assert call1.status_code == 200
    data1 = json.loads(call1.json()["result"]["content"][0]["text"])
    assert data1["merged"] is False

    call2 = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "add_media",
                "arguments": {"title": "Mario Kart World", "platform": "Switch 2", "media_type": "Games"},
            },
        },
    )
    assert call2.status_code == 200
    data2 = json.loads(call2.json()["result"]["content"][0]["text"])
    assert data2["merged"] is True
    assert data2["item_id"] == data1["item_id"]

    search = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "search_media", "arguments": {"q": "Mario Kart World"}},
        },
    )
    assert search.status_code == 200
    sdata = json.loads(search.json()["result"]["content"][0]["text"])
    assert sdata["count"] == 1
    assert uuid.UUID(sdata["items"][0]["id"]) == uuid.UUID(data1["item_id"])
    assert len(session.exec(select(MediaItem)).all()) == 1


def test_edition_completeness_and_monthly_spend(client: TestClient):
    a = client.post(
        "/api/media/",
        json={"title": "Dune", "media_type": "Movies", "purchase_price": 20, "purchase_date": "2026-10-06T00:00:00"},
    ).json()
    client.post("/api/media/", json={"title": "Halo", "media_type": "Games", "purchase_price": 5})
    r = client.put(f"/api/media/{a['item_id']}", json={"edition": "Steelbook", "completeness": "sealed"})
    assert r.status_code == 200 and (r.json()["edition"], r.json()["completeness"]) == ("Steelbook", "sealed")
    assert client.put(f"/api/media/{a['item_id']}", json={"completeness": "mint-ish"}).status_code == 422
    an = client.get("/api/analytics/").json()
    assert an["spend_by_month"] == [{"month": "2026-10", "spent": 20.0, "items": 1}]
    assert (an["undated_items"], an["valued_items"]) == (1, 0)


def test_card_categories_map_to_collectibles():
    from dedupe import normalize_media_type

    assert normalize_media_type("verzamelkaart") == normalize_media_type("TCG") == "Collectibles"


def test_unknown_platform_merges_into_known_platform(client: TestClient, session: Session):
    """An invoice without format ("Physical") merges into the snapped Blu-ray, and vice versa."""
    snapped = client.post(
        "/api/media/", json={"title": "Oppenheimer", "platform": "4K UHD Blu-ray", "media_type": "Movies"}
    ).json()
    invoice = client.post(
        "/api/media/", json={"title": "Oppenheimer", "platform": "Physical", "media_type": "Movies"}
    ).json()
    assert invoice["merged"] is True and invoice["item_id"] == snapped["id"]

    first = client.post("/api/media/", json={"title": "Tenet", "media_type": "Movies"}).json()
    later = client.post("/api/media/", json={"title": "Tenet", "platform": "Blu-ray", "media_type": "Movies"}).json()
    assert later["merged"] is True and later["item_id"] == first["id"]
    assert session.get(MediaItem, uuid.UUID(first["id"])).platform == "Blu-ray"

    # Two known, different platforms still stay apart (guarded by the existing Minecraft test too).
    other = client.post("/api/media/", json={"title": "Oppenheimer", "platform": "DVD", "media_type": "Movies"}).json()
    assert other["merged"] is False


def test_snap_shelf_returns_every_item(client: TestClient, monkeypatch):
    """A shelf photo yields one preview per item; known ones are flagged, the photo is not attached."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    client.post("/api/settings/", json={"ai_provider": "gemini", "gemini_api_key": "test-key"})
    known = client.post("/api/media/", json={"title": "Dune", "platform": "Physical", "media_type": "Movies"}).json()

    shelf = [
        SnapResult(title="Dune", platform="4K UHD Blu-ray", year=2021, estimated_category="Movies"),
        SnapResult(title="Tenet", platform="Blu-ray", year=2020, estimated_category="Movies"),
    ]
    with patch("routes_media.parse_media_image", return_value=shelf):
        res = client.post(
            "/api/media/snap",
            files={"file": ("shelf.jpg", b"fake-jpeg-bytes", "image/jpeg")},
            data={"save_image": "true"},
        )
    assert res.status_code == 200
    items = res.json()["items"]
    assert [i["title"] for i in items] == ["Dune", "Tenet"]
    assert items[0]["already_in_collection"] is True and items[0]["item_id"] == known["id"]
    assert items[1]["already_in_collection"] is False
    assert all(i["image_url"] is None for i in items)
    assert res.json()["title"] == "Dune"  # first item stays at top level for older clients


def test_snap_paste_from_external_ai(client: TestClient):
    """The prompt is served for copy-paste; a chat-style answer becomes the same review list."""
    prompt = client.get("/api/media/snap/prompt").json()["prompt"]
    assert '{"items": [...]}' in prompt

    client.post("/api/media/", json={"title": "Rush", "platform": "Blu-ray", "media_type": "Movies"})
    answer = (
        'Here you go:\n```json\n{"items": [{"title": "Rush", "platform": "Blu-ray", "estimated_category": "Movies"},'
        ' {"title": "Gran Torino", "platform": "Blu-ray", "year": 2008, "estimated_category": "Movies"}]}'
        "\n```\nAnything else?"
    )
    res = client.post("/api/media/snap/preview", json={"text": answer})
    assert res.status_code == 200
    items = res.json()["items"]
    assert [i["title"] for i in items] == ["Rush", "Gran Torino"]
    assert items[0]["already_in_collection"] is True and items[1]["already_in_collection"] is False

    bad = client.post("/api/media/snap/preview", json={"text": "Sorry, I can't see any titles."})
    assert bad.status_code == 400


def test_box_set_contents_can_be_unchecked(client: TestClient):
    item = client.post(
        "/api/media/", json={"title": "Harry Potter: The Complete 8-Film Collection", "media_type": "Movies"}
    ).json()
    contents = [
        {"title": "Philosopher's Stone", "year": 2001, "owned": True},
        {"title": "Chamber of Secrets", "year": 2002, "owned": False},
    ]
    res = client.put(f"/api/media/{item['id']}", json={"contents": contents})
    assert res.status_code == 200
    assert client.get(f"/api/media/{item['id']}").json()["contents"] == contents


def test_search_finds_film_inside_box_set(client: TestClient):
    box = client.post(
        "/api/media/", json={"title": "The Lord of the Rings: The Motion Picture Trilogy", "media_type": "Movies"}
    ).json()
    client.put(
        f"/api/media/{box['id']}",
        json={
            "contents": [
                {"title": "The Lord of the Rings: The Return of the King", "year": 2003, "owned": True},
                {"title": "The Hobbit: An Unexpected Journey", "year": 2012, "owned": False},
            ]
        },
    )
    client.post("/api/media/", json={"title": "Oppenheimer", "media_type": "Movies"})

    assert [i["title"] for i in client.get("/api/media/?q=return of the king").json()] == [box["title"]]
    assert client.get("/api/media/?q=hobbit").json() == []  # not in this box
    assert client.get("/api/media/?q=owned").json() == []  # JSON keys are not content
    assert [i["title"] for i in client.get("/api/media/?q=oppen").json()] == ["Oppenheimer"]


def test_digital_copies_per_account_and_value_split(client: TestClient):
    disc = client.post(
        "/api/media/",
        json={
            "title": "Astro Bot",
            "platform": "PS5",
            "media_type": "Games",
            "purchase_price": 60,
            "completeness": "complete",
        },
    ).json()
    mine = client.post(
        "/api/media/",
        json={
            "title": "Astro Bot",
            "platform": "PS5",
            "media_type": "Games",
            "purchase_price": 40,
            "completeness": "digital",
            "account": "PJ",
        },
    ).json()
    assert mine["merged"] is False and mine["completeness"] == "digital" and mine["account"] == "PJ"
    again = client.post(
        "/api/media/",
        json={
            "title": "Astro Bot",
            "platform": "PS5",
            "media_type": "Games",
            "completeness": "digital",
            "account": "pj",
        },
    ).json()
    assert again["merged"] is True and again["item_id"] == mine["id"]  # same account: a duplicate
    kid = client.post(
        "/api/media/",
        json={
            "title": "Astro Bot",
            "platform": "PS5",
            "media_type": "Games",
            "completeness": "digital",
            "account": "Kids",
        },
    ).json()
    assert kid["merged"] is False and len({disc["id"], mine["id"], kid["id"]}) == 3

    a = client.get("/api/analytics/").json()
    assert a["total_collection_value"] == 60  # digital has no resale value
    assert (a["total_spent"], a["physical_spent"], a["digital_spent"]) == (100, 60, 40)
    assert a["digital_by_account"] == {"PJ": 1, "Kids": 1}


def test_snap_paste_as_digital_library(client: TestClient):
    client.post("/api/media/", json={"title": "Astro Bot", "platform": "PS5", "media_type": "Games"})
    res = client.post(
        "/api/media/snap/preview",
        json={
            "text": '{"items": [{"title": "Astro Bot", "platform": "PS5", "estimated_category": "Games"}]}',
            "digital": True,
            "account": " PJ ",
        },
    ).json()
    item = res["items"][0]
    assert item["already_in_collection"] is False  # the disc copy is not this digital copy
    assert (item["completeness"], item["account"]) == ("digital", "PJ")


def test_invoice_after_canonical_rename_still_merges(client: TestClient, session: Session):
    """Enrichment renamed the item; the next invoice line still carries the shop codes."""
    item = client.post(
        "/api/media/",
        json={"title": "The Legend of Zelda: Ocarina of Time", "platform": "Switch 2", "media_type": "Games"},
    ).json()
    again = client.post(
        "/api/media/",
        json={
            "title": "NSW2 ZELDA OCARINA OF TIME NL",
            "platform": "Switch 2",
            "media_type": "Games",
            "source": "paperless",
            "external_ref": "inv-2",
        },
    ).json()
    assert again["merged"] is True and again["item_id"] == item["id"]


def test_platform_wildcard_does_not_guess_between_two_copies(client: TestClient, session: Session):
    client.post("/api/media/", json={"title": "FIFA 23", "platform": "PS4", "media_type": "Games"})
    client.post("/api/media/", json={"title": "FIFA 23", "platform": "Nintendo Switch", "media_type": "Games"})
    unknown = client.post("/api/media/", json={"title": "FIFA 23", "media_type": "Games"}).json()
    assert unknown["merged"] is False
    assert len(session.exec(select(MediaItem)).all()) == 3


def test_search_box_set_film_with_accents(client: TestClient):
    box = client.post("/api/media/", json={"title": "Pokémon Movie Collection", "media_type": "Movies"}).json()
    client.put(
        f"/api/media/{box['id']}",
        json={"contents": [{"title": "Pokémon: The First Movie", "year": 1998, "owned": True}]},
    )
    assert [i["id"] for i in client.get("/api/media/?q=Pokémon: The First").json()] == [box["id"]]


def test_merge_keeps_edition_and_condition(client: TestClient, session: Session):
    item = client.post("/api/media/", json={"title": "Tenet", "platform": "Blu-ray", "media_type": "Movies"}).json()
    client.post(
        "/api/media/",
        json={
            "title": "Tenet",
            "platform": "Blu-ray",
            "media_type": "Movies",
            "edition": "Steelbook",
            "completeness": "sealed",
        },
    )
    stored = session.get(MediaItem, uuid.UUID(item["id"]))
    session.refresh(stored)
    assert (stored.edition, stored.completeness) == ("Steelbook", "sealed")


def test_optional_password(client: TestClient, monkeypatch):
    import base64

    assert client.get("/api/media/").status_code == 200  # off by default
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    res = client.get("/api/media/")
    assert res.status_code == 401 and res.headers["www-authenticate"].startswith("Basic")
    good = "Basic " + base64.b64encode(b"admin:s3cret").decode()
    bad = "Basic " + base64.b64encode(b"admin:wrong").decode()
    assert client.get("/api/media/", headers={"Authorization": good}).status_code == 200
    assert client.get("/api/media/", headers={"Authorization": bad}).status_code == 401
    assert client.get("/").status_code == 200  # health check stays open
    assert client.post("/api/sync/webhook", json={}).status_code == 401  # own token, not the password


def test_webhook_digital_copy_per_account(client: TestClient, session: Session, monkeypatch):
    """A digital purchase is its own item per store account, apart from a physical disc of the same game."""
    monkeypatch.setenv("WEBHOOK_TOKEN", "secret-webhook-token")
    headers = {"X-Webhook-Token": "secret-webhook-token"}
    base = {"title": "Grand Theft Auto VI", "platform": "PS5", "media_type": "game"}

    disc = client.post(
        "/api/sync/webhook", json={**base, "external_ref": "paperless:1:0", "store": "MediaMarkt"}, headers=headers
    )
    psn = client.post(
        "/api/sync/webhook",
        json={
            **base,
            "external_ref": "paperless:2:0",
            "store": "PlayStation Store",
            "completeness": "digital",
            "account": "PlayStation Store",
        },
        headers=headers,
    )
    assert disc.status_code == 200 and psn.status_code == 200
    assert psn.json()["merged"] is False
    assert psn.json()["item_id"] != disc.json()["item_id"]

    item = session.get(MediaItem, uuid.UUID(psn.json()["item_id"]))
    assert item.completeness == "digital"
    assert item.account == "PlayStation Store"

    bad = client.post("/api/sync/webhook", json={**base, "completeness": "boxed"}, headers=headers)
    assert bad.status_code == 422


def test_webhook_resync_fills_digital_on_existing_item(client: TestClient, session: Session, monkeypatch):
    """Items synced before the webhook knew 'digital' get it on the next sync with the same external_ref."""
    monkeypatch.setenv("WEBHOOK_TOKEN", "secret-webhook-token")
    headers = {"X-Webhook-Token": "secret-webhook-token"}
    payload = {
        "title": "Anno 117: Pax Romana",
        "platform": "PC",
        "media_type": "game",
        "external_ref": "paperless:508:0",
        "store": "Steam",
    }

    first = client.post("/api/sync/webhook", json=payload, headers=headers).json()
    again = client.post(
        "/api/sync/webhook", json={**payload, "completeness": "digital", "account": "Steam"}, headers=headers
    ).json()
    assert again["merged"] is True and again["item_id"] == first["item_id"]

    item = session.get(MediaItem, uuid.UUID(first["item_id"]))
    session.refresh(item)
    assert (item.completeness, item.account) == ("digital", "Steam")


def test_barcode_dedupe_respects_copy_kind(client: TestClient):
    disc = client.post(
        "/api/media/",
        json={"title": "Astro Bot", "platform": "PS5", "media_type": "Games", "barcode": "0711719582687"},
    ).json()
    digital = client.post(
        "/api/media/",
        json={
            "title": "Astro Bot",
            "platform": "PS5",
            "media_type": "Games",
            "barcode": "0711719582687",
            "completeness": "digital",
            "account": "PJ",
        },
    ).json()
    assert digital["merged"] is False and digital["id"] != disc["id"]

    disc2 = client.post(
        "/api/media/",
        json={"title": "Astro Bot", "platform": "PS5", "media_type": "Games", "barcode": "0711719582687"},
    ).json()
    assert disc2["merged"] is True and disc2["item_id"] == disc["id"]


def test_delete_location_clears_item_reference(client: TestClient):
    loc = client.post("/api/locations/", json={"name": "Game Cabinet"}).json()
    item = client.post("/api/media/", json={"title": "Hades", "location_id": loc["id"]}).json()
    assert client.delete(f"/api/locations/{loc['id']}").status_code == 200
    assert client.get(f"/api/media/{item['id']}").json()["location_id"] is None


def test_delete_media_removes_cover_file_and_update_can_clear_nullable_fields(
    client: TestClient, tmp_path, monkeypatch
):
    import covers

    monkeypatch.setattr(covers, "UPLOAD_DIR", str(tmp_path))
    item = client.post("/api/media/", json={"title": "Dune", "year": 2021, "purchase_price": 19.99}).json()
    cleared = client.put(f"/api/media/{item['id']}", json={"year": None, "purchase_price": None}).json()
    assert cleared["year"] is None and cleared["purchase_price"] is None
    assert client.put(f"/api/media/{item['id']}", json={"title": "   "}).status_code == 400

    covers = tmp_path / "covers"
    covers.mkdir()
    cover_file = covers / f"{item['id']}.jpg"
    cover_file.write_bytes(b"jpg")
    assert client.delete(f"/api/media/{item['id']}").status_code == 200
    assert not cover_file.exists()


def test_snap_saved_extension_uses_content_type_not_filename(client: TestClient, tmp_path, monkeypatch):
    import covers

    monkeypatch.setattr(covers, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    client.post("/api/settings/", json={"ai_provider": "gemini", "gemini_api_key": "test-key"})
    fake_ai = SnapResult(title="Dune", platform="Blu-ray", year=2021, estimated_category="Movies")
    with patch("routes_media.parse_media_image", return_value=[fake_ai]):
        res = client.post(
            "/api/media/snap",
            files={"file": ("payload.html", b"fake-jpeg", "image/jpeg")},
            data={"save_image": "true"},
        )
    assert res.status_code == 200
    assert res.json()["image_url"].endswith(".jpg")


def test_sheets_sync_rejects_non_http_scheme_and_settings_keep_unset_secrets(client: TestClient, session: Session):
    client.post(
        "/api/settings/",
        json={"ai_provider": "litellm", "litellm_api_key": "sk-keep-me-1234", "google_sheet_url": "file:///etc/passwd"},
    )
    assert client.post("/api/sync/sheets").status_code == 400

    # Partial settings update does not wipe other provider keys
    client.post("/api/settings/", json={"ai_provider": "gemini", "gemini_api_key": "fake-gemini-other-1234"})
    session.expire_all()
    stored = session.get(AppSettings, 1)
    assert stored.litellm_api_key == "sk-keep-me-1234"
    assert stored.gemini_api_key == "fake-gemini-other-1234"


def test_webhook_stores_mail_links_per_purchase(client: TestClient, session: Session, monkeypatch):
    """The original receipt mail (Gmail and Mail Archiver) is kept on the purchase and listed with the sources."""
    monkeypatch.setenv("WEBHOOK_TOKEN", "secret-webhook-token")
    headers = {"X-Webhook-Token": "secret-webhook-token"}
    payload = {
        "title": "Grand Theft Auto VI",
        "platform": "PS5",
        "media_type": "game",
        "external_ref": "paperless:544:0",
        "receipt_url": "https://paperless.example/documents/544/details",
        "mail_url": "https://mail.google.com/mail/u/0/#search/rfc822msgid:abc%40x",
        "mail_archive_url": "https://mail.example/Emails/Details/141532",
    }
    item_id = client.post("/api/sync/webhook", json=payload, headers=headers).json()["item_id"]
    sources = client.get(f"/api/media/{item_id}/sources").json()
    assert sources[0]["mail_url"] == payload["mail_url"]
    assert sources[0]["mail_archive_url"] == payload["mail_archive_url"]

    # Items synced before the links existed get them on the next sync with the same external_ref.
    first = {
        **payload,
        "external_ref": "paperless:545:0",
        "mail_url": None,
        "mail_archive_url": None,
        "title": "Mafia III",
    }
    other = client.post("/api/sync/webhook", json=first, headers=headers).json()["item_id"]
    client.post(
        "/api/sync/webhook",
        json={**first, "mail_archive_url": "https://mail.example/Emails/Details/1"},
        headers=headers,
    )
    assert (
        client.get(f"/api/media/{other}/sources").json()[0]["mail_archive_url"]
        == "https://mail.example/Emails/Details/1"
    )


def test_creator_separates_books_and_book_head_merges_with_subtitle(client: TestClient):
    otto = client.post(
        "/api/media/",
        json={"title": "Sweet", "creator": "Yotam Ottolenghi", "platform": "Hardcover", "media_type": "Books"},
    ).json()
    erin = client.post(
        "/api/media/",
        json={"title": "Sweet", "creator": "Erin McCarthy", "platform": "Hardcover", "media_type": "Books"},
    ).json()
    assert erin["merged"] is False and erin["id"] != otto["id"]

    # Short spine title merges into full subtitle title when creator matches (or is unknown)
    full = client.post(
        "/api/media/",
        json={
            "title": "Vegabijbel: Van pompoenstoof tot courgettespaghetti en van falafel tot knolselderijsteak",
            "creator": "Isabel Boerdam",
            "platform": "Hardcover",
            "media_type": "Books",
        },
    ).json()
    spine = client.post(
        "/api/media/",
        json={"title": "Vegabijbel", "platform": "Physical", "media_type": "Books", "purchase_price": 34.99},
    ).json()
    assert spine["merged"] is True and spine["item_id"] == full["id"]
    assert [i["id"] for i in client.get("/api/media/?q=Ottolenghi").json()] == [otto["id"]]


def test_mcp_digital_item_with_account_shows_in_search(client: TestClient):
    import json

    def call(name, arguments):
        res = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}},
        )
        return json.loads(res.json()["result"]["content"][0]["text"])

    added = call(
        "add_media",
        {"title": "Hades", "platform": "PC", "completeness": "digital", "account": "steam-peter"},
    )
    assert added["merged"] is False
    item = call("search_media", {"q": "Hades"})["items"][0]
    assert (item["completeness"], item["account"]) == ("digital", "steam-peter")
    assert "error" in call("add_media", {"title": "X", "completeness": "mint"})
