"""Regression tests for the 2026-11-26 full review."""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from dedupe import strip_shop_codes, titles_match


@pytest.mark.parametrize(
    "a,b",
    [
        ("Final Fantasy VII", "Final Fantasy VIII"),
        ("Final Fantasy VIII", "Final Fantasy VII"),
        ("Civilization V", "Civilization VI"),
        ("Rocky II", "Rocky III"),
    ],
)
def test_different_roman_numerals_are_different_sequels(a, b):
    assert not titles_match(a, b)


@pytest.mark.parametrize("title", ["The Skeleton Key", "Let It Be", "Full Steam", "Half-Life"])
def test_shop_code_stripping_keeps_real_words(title):
    assert strip_shop_codes(title) == title


@pytest.mark.parametrize(
    "title, want",
    [
        ("THE BEATLES LET IT BE", "THE BEATLES LET IT BE"),
        ("THE SKELETON KEY", "THE SKELETON KEY"),
        ("ZELDA OCARINA OF TIME NL", "ZELDA OCARINA OF TIME"),
        ("ZELDA NL", "ZELDA"),
        ("ZELDA NL KEY", "ZELDA"),  # a real code before the word code: both go
        ("Zelda NL", "Zelda"),
    ],
)
def test_all_caps_invoice_keeps_title_words_that_are_also_codes(title, want):
    assert strip_shop_codes(title) == want


def test_shop_codes_are_still_stripped():
    assert strip_shop_codes("NSW2 ZELDA OCARINA OF TIME NL") == "ZELDA OCARINA OF TIME"
    assert strip_shop_codes("Planet Zoo Steam Key GLOBAL") == "Planet Zoo"
    assert strip_shop_codes("World of Warcraft: Midnight EU PC Battle.net Altergift") == "World of Warcraft: Midnight"


def test_truncated_title_does_not_guess_between_two_sequels(client: TestClient, session: Session):
    for n in ("2", "3"):
        client.post(
            "/api/media/", json={"title": f"Call of Duty: Modern Warfare {n}", "platform": "PS5", "media_type": "Games"}
        )
    res = client.post(
        "/api/media/", json={"title": "Call of Duty: Modern Warfare...", "platform": "PS5", "media_type": "Games"}
    ).json()
    assert res["merged"] is False
    # with one candidate the cut-off title still finds it
    client.post("/api/media/", json={"title": "World of Warcraft: Midnight", "platform": "PC", "media_type": "Games"})
    hit = client.post(
        "/api/media/", json={"title": "World of Warcraft: M...", "platform": "PC", "media_type": "Games"}
    ).json()
    assert hit["merged"] is True


def test_item_without_media_type_matches_a_typed_one(client: TestClient):
    first = client.post("/api/media/", json={"title": "Hades", "platform": "PS5"}).json()
    again = client.post("/api/media/", json={"title": "Hades", "platform": "PS5", "media_type": "Games"}).json()
    assert again["merged"] is True and again["item_id"] == first["id"]


# --- Sheets import ---------------------------------------------------------------------------


def _sheet(monkeypatch, client, csv_text: str):
    import urllib.request

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return csv_text.encode()

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **kw: _Resp())
    client.post("/api/settings/", json={"ai_provider": "litellm", "google_sheet_url": "https://example.com/s.csv"})
    return client.post("/api/sync/sheets")


def test_sheet_columns_dates_and_prices(client: TestClient, session: Session, monkeypatch):
    csv_text = 'Store Name,Title,Location,Price,Date,Platform\nCoolblue,Astro Bot,Shelf A,"1.299,00",01-11-2026,PS5\n'
    assert _sheet(monkeypatch, client, csv_text).json()["imported_count"] == 1
    item = client.get("/api/media/").json()[0]
    assert (item["title"], item["store"], item["media_type"]) == ("Astro Bot", "Coolblue", "Games")
    assert item["purchase_price"] == 1299.0 and item["purchase_date"].startswith("2026-11-01")
    assert [loc["name"] for loc in client.get("/api/locations/").json()] == ["Shelf A"]


def test_sheet_reimport_adds_no_purchases(client: TestClient, monkeypatch):
    csv_text = "Title,Platform,Price\nHades,PS5,20\nDune,Blu-ray,10\n,PS5,5\n"
    first = _sheet(monkeypatch, client, csv_text).json()
    assert (first["imported_count"], first["skipped_count"]) == (2, 1)
    again = _sheet(monkeypatch, client, csv_text).json()
    assert (again["imported_count"], again["merged_count"]) == (0, 2)
    for item in client.get("/api/media/").json():
        assert len(client.get(f"/api/media/{item['id']}/sources").json()) == 1


def test_sheet_without_title_column_is_refused(client: TestClient, monkeypatch):
    assert _sheet(monkeypatch, client, "Platform,Price\nPS5,20\n").status_code == 400


# --- Webhook -----------------------------------------------------------------------------------


def test_webhook_is_lenient_on_types_and_strict_on_meaning(client: TestClient, monkeypatch):
    monkeypatch.setenv("WEBHOOK_TOKEN", "t")
    post = lambda body: client.post("/api/sync/webhook", json=body, headers={"X-Webhook-Token": "t"})  # noqa: E731
    ok = post({"title": "Hades", "barcode": 5026555433921, "purchase_price": "24,99", "force": "false"})
    assert ok.status_code == 200
    item = client.get(f"/api/media/{ok.json()['item_id']}").json()
    assert (item["barcode"], item["purchase_price"]) == ("5026555433921", 24.99)
    # force:"false" is not a forced second copy
    assert post({"title": "Hades", "force": "false"}).json()["merged"] is True
    assert post({"title": "Hades", "year": "abc"}).status_code == 422
    # automation sends "" for unknown values: not an error
    blanks = {"title": "Celeste", "year": "", "purchase_date": "", "completeness": "", "location": "", "barcode": ""}
    assert post(blanks).status_code == 200
    assert post({"title": "  "}).status_code == 422


# --- Analytics, auth, edits --------------------------------------------------------------------


def test_analytics_zero_value_and_documents_are_not_purchases(client: TestClient):
    # an order mail and an invoice for one purchase: two sources, spent once
    client.post("/api/media/", json={"title": "Hades", "platform": "PS5", "media_type": "Games", "purchase_price": 60})
    client.post("/api/media/", json={"title": "Hades", "platform": "PS5", "media_type": "Games", "purchase_price": 60})
    broken = client.post(
        "/api/media/", json={"title": "Old Disc", "platform": "DVD", "media_type": "Movies", "purchase_price": 15}
    ).json()
    client.put(f"/api/media/{broken['id']}", json={"current_value": 0})
    a = client.get("/api/analytics/").json()
    assert a["total_spent"] == 75
    assert a["total_collection_value"] == 60  # Hades at its price, the worthless disc at 0 (not at 15)


def test_password_with_non_ascii_characters(client: TestClient, monkeypatch):
    import base64

    monkeypatch.setenv("APP_PASSWORD", "pässwörd€")
    header = "Basic " + base64.b64encode("admin:pässwörd€".encode()).decode()
    assert client.get("/api/media/", headers={"Authorization": header}).status_code == 200
    assert client.get("/api/media/").status_code == 401


def test_a_title_you_edit_is_not_renamed_by_the_lookup(client: TestClient, session: Session, monkeypatch):
    import enrich
    from models import MediaItem

    monkeypatch.setenv("WEBHOOK_TOKEN", "t")
    res = client.post(
        "/api/sync/webhook", json={"title": "NSW2 ZELDA TOTK NL"}, headers={"X-Webhook-Token": "t"}
    ).json()
    item = session.get(MediaItem, __import__("uuid").UUID(res["item_id"]))
    assert enrich.needs_name(item)
    client.put(f"/api/media/{res['item_id']}", json={"title": "ZELDA"})
    session.refresh(item)
    assert not enrich.needs_name(item)


def test_vision_config_per_provider(monkeypatch):
    from types import SimpleNamespace

    from ai_service import vision_config

    lite = SimpleNamespace(
        ai_provider="litellm", litellm_api_key="k", litellm_base_url="http://proxy:4000", litellm_model="vision-fast"
    )
    assert vision_config(lite) == ("openai/vision-fast", "k", "http://proxy:4000")
    ollama = SimpleNamespace(ai_provider="ollama", ollama_base_url="http://gpu:11434", ollama_model=None)
    assert vision_config(ollama) == ("ollama/llava", "", "http://gpu:11434")
    # No default URL (the old "localhost" was the container itself): a clear error instead.
    with pytest.raises(ValueError, match="No base URL for the AI provider LiteLLM"):
        vision_config(SimpleNamespace(**{**vars(lite), "litellm_base_url": None}))
    with pytest.raises(ValueError, match="No base URL for the AI provider Ollama"):
        vision_config(SimpleNamespace(**{**vars(ollama), "ollama_base_url": ""}))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="No API key for the AI provider Gemini. Set it under Settings > AI provider"):
        vision_config(SimpleNamespace(ai_provider="gemini", gemini_api_key=None))
    with pytest.raises(ValueError, match="Gemini.*GEMINI_API_KEY"):  # a new install: no settings row yet
        vision_config(None)


def test_migrations_run_on_an_empty_database_with_an_encoded_password(tmp_path, monkeypatch):
    """The whole Alembic chain on a fresh SQLite file; '%' in the URL used to crash configparser."""
    import sqlite3

    import main

    db = tmp_path / "p%40ss.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db}")
    main.init_db()
    main.init_db()  # idempotent
    con = sqlite3.connect(db)
    cols = {r[1] for r in con.execute("PRAGMA table_info(mediaitem)")}
    assert {"contents", "account", "creator", "external_url"} <= cols
    assert con.execute("SELECT count(*) FROM alembic_version").fetchone()[0] == 1


def test_webhook_accepts_the_n8n_paperless_body(client: TestClient, monkeypatch):
    """The exact shape the paperless-media-sync workflow sends (nulls, `categorie`, date-only, ref per line)."""
    monkeypatch.setenv("WEBHOOK_TOKEN", "t")
    body = {
        "title": "PS5 ASTRO BOT NL",
        "platform": None,
        "categorie": "game",
        "purchase_price": 59.99,
        "purchase_date": "2026-11-01",
        "store": "PlayStation Store",
        "external_ref": "paperless:1234:0",
        "receipt_url": "https://paperless.example.com/documents/1234/details",
        "source": "paperless",
        "mail_url": None,
        "mail_archive_url": "https://mail.example.com/m/1",
        "completeness": "digital",
        "account": "PlayStation Store",
    }
    res = client.post("/api/sync/webhook", json=body, headers={"X-Webhook-Token": "t"})
    assert res.status_code == 200 and res.json()["merged"] is False
    item = client.get(f"/api/media/{res.json()['item_id']}").json()
    assert (item["media_type"], item["completeness"], item["account"]) == ("Games", "digital", "PlayStation Store")
    assert item["purchase_date"].startswith("2026-11-01") and item["source"] == "paperless"
    again = client.post("/api/sync/webhook", json=body, headers={"X-Webhook-Token": "t"}).json()
    assert again["merged"] is True and again["match_reason"] == "external_ref"


def test_dutch_version_tag_and_le_are_shop_noise():
    assert strip_shop_codes("Legend of Zelda: Skyward Sword HD NL Versie") == "Legend of Zelda: Skyward Sword HD"
    assert strip_shop_codes("The Last of Us 2 LE") == "The Last of Us 2"
    # find_or_merge compares the shop-free title too
    assert titles_match(
        strip_shop_codes("Legend of Zelda: Skyward Sword HD NL Versie"), "The Legend of Zelda: Skyward Sword HD"
    )
    # real words stay
    assert strip_shop_codes("Pokémon FireRed Version") == "Pokémon FireRed Version"
    assert strip_shop_codes("Circle") == "Circle"
    assert strip_shop_codes("Le Mans Ultimate") == "Le Mans Ultimate"


@pytest.mark.parametrize(
    "a,b,expected",
    [
        (
            "Teenage Mutant Ninja Turtles: The Last Ronin",
            "Teenage Mutant Ninja Turtles: The Last Ronin - The Lost Years",
            False,
        ),
        (
            "Teenage Mutant Ninja Turtles: The Last Ronin",
            "Teenage Mutant Ninja Turtles: The Last Ronin II: Re-Evolution",
            False,
        ),
        (
            "Harry Potter and the Philosopher's Stone",
            "Harry Potter and the Chamber of Secrets",
            False,
        ),
        (
            "Zelda: Tears of the Kingdom",
            "The Legend of Zelda: Tears of the Kingdom",
            True,
        ),
        (
            "Teenage Mutant Ninja Turtles: The Last Ronin",
            "Teenage Mutant Ninja Turtles: The Last Ronin – The Lost Years",
            False,
        ),
        (
            "Teenage Mutant Ninja Turtles: The Last Ronin",
            "Teenage Mutant Ninja Turtles: The Last Ronin: The Lost Years",
            False,
        ),
        (
            "Teenage Mutant Ninja Turtles: The Last Ronin...",
            "Teenage Mutant Ninja Turtles: The Last Ronin - The Lost Years",
            True,
        ),
        (
            "Zelda: Tears of the Kingdom - Deluxe Edition",
            "The Legend of Zelda: Tears of the Kingdom",
            True,
        ),
    ],
)
def test_subtitle_after_separator_is_different_installment(a, b, expected):
    assert titles_match(a, b) is expected
    assert titles_match(b, a) is expected


@pytest.mark.parametrize(
    "a, b, expected",
    [
        ("Diablo 3", "Diablo III", True),
        ("Mafia 3", "Mafia III", True),
        ("Battlefield 4", "Battlefield IV", True),
        ("Diablo 2", "Diablo III", False),
        ("Spider-Man", "Spider-Man 2", False),
        ("FIFA 10", "FIFA 11", False),
        ("Final Fantasy 7", "Final Fantasy VIII", False),
    ],
)
def test_sequel_digit_equals_roman_numeral(a, b, expected):
    # IGDB names sequels with the numeral, invoices often with the digit (2026-11-28: Diablo 3, Mafia 3).
    assert titles_match(a, b) is expected
    assert titles_match(b, a) is expected


def test_platform_spellings_of_igdb_and_classifier_are_the_same():
    from dedupe import normalize_platform

    assert normalize_platform("PS Vita") == normalize_platform("PlayStation Vita") == "playstation vita"
    assert normalize_platform("Xbox360") == normalize_platform("Xbox 360") == "xbox 360"
    assert normalize_platform("Xbox") != normalize_platform("Xbox 360")
    assert normalize_platform("iOS") == normalize_platform("iPhone") == "ios"


@pytest.mark.parametrize(
    "spellings, name",
    [
        (["DVD", "dvd"], "DVD"),
        (["Switch2", "Switch 2", "NSwitch 2", "Nintendo Switch2", "NSW2"], "Nintendo Switch 2"),
        (["Blu-ray 3D", "Blu ray 3D", "Bluray 3D", "3D Blu-ray", "3D Bluray"], "Blu-ray 3D"),
        (["PSVita", "PS Vita", "PlayStation Vita"], "PS Vita"),
    ],
)
def test_platform_spellings_get_one_name(spellings, name):
    from dedupe import canonical_platform

    assert {canonical_platform(s) for s in spellings} == {name}


def test_known_platforms_are_stored_under_one_name(session, client):
    """Two names for one platform ("Switch", "Nintendo Switch") showed as two platforms in filters and Insights
    (2026-11-29)."""
    from dedupe import canonical_platform, find_or_merge

    assert canonical_platform("Switch") == canonical_platform("NSW") == "Nintendo Switch"
    assert canonical_platform("Xbox360") == "Xbox 360" and canonical_platform("PlayStation 5") == "PS5"
    assert canonical_platform("Wii") == "Wii"  # unknown: kept
    item, _, _ = find_or_merge(session, title="Mario Kart World", platform="Switch 2", media_type="Games")
    assert item.platform == "Nintendo Switch 2"
    r = client.put(f"/api/media/{item.id}", json={"platform": "ps5 "})
    assert r.json()["platform"] == "PS5"
