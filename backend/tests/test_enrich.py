import httpx
import pytest
from sqlmodel import Session, select

import covers
import enrich
import lookup_games
import lookup_http
from models import AppSettings, ItemSource, MediaItem


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(covers, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(lookup_http, "MIN_INTERVAL", {})
    monkeypatch.setattr(lookup_http, "_warned", set())
    lookup_games._igdb_token.clear()
    for k in ("TMDB_API_KEY", "IGDB_CLIENT_ID", "IGDB_CLIENT_SECRET"):
        monkeypatch.delenv(k, raising=False)


IMG = b"\xff\xd8\xff fake jpeg"


def make_client(calls):
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(str(req.url))
        host, path = req.url.host, req.url.path
        assert req.headers["user-agent"].startswith("media-overview/")
        if host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if host == "api.igdb.com":
            return httpx.Response(
                200,
                json=[
                    {
                        "name": "Marvel's Wolverine",
                        "first_release_date": 1695859200,
                        "cover": {"image_id": "co1"},
                        "platforms": [{"name": "PlayStation 5", "abbreviation": "PS5"}],
                    },
                    {
                        "name": "Marvel's Wolverine",
                        "cover": {"image_id": "co2"},
                        "platforms": [{"name": "PC (Microsoft Windows)", "abbreviation": "PC"}],
                    },
                ],
            )
        if host == "images.igdb.com" or host == "image.tmdb.org":
            return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})
        if host == "api.themoviedb.org" and path.endswith("/search/collection"):
            if req.url.params["query"] == "Bond":
                return httpx.Response(
                    200, json={"results": [{"id": 645, "name": "James Bond Collection", "poster_path": "/bond.jpg"}]}
                )
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"id": 1, "name": "The Lord of the Rings (Animated) Collection", "poster_path": "/anim.jpg"},
                        {"id": 119, "name": "The Lord of the Rings Collection", "poster_path": "/lotr.jpg"},
                    ]
                },
            )
        if host == "api.themoviedb.org" and path.startswith("/3/collection/"):
            return httpx.Response(
                200,
                json={
                    "parts": [
                        {"title": "The Two Towers", "release_date": "2002-12-18"},
                        {"title": "The Fellowship of the Ring", "release_date": "2001-12-18"},
                        {"title": "Untitled", "release_date": ""},
                    ]
                },
            )
        if host == "api.themoviedb.org":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "media_type": "movie",
                            "title": "Dune",
                            "release_date": "2021-09-15",
                            "poster_path": "/dune.jpg",
                        }
                    ]
                },
            )
        if host == "openlibrary.org":
            return httpx.Response(200, json={"docs": [{"title": "Dune", "first_publish_year": 1965, "cover_i": 42}]})
        if host == "covers.openlibrary.org":
            return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})
        if host == "musicbrainz.org":
            return httpx.Response(
                200,
                json={
                    "release-groups": [
                        {
                            "id": "rg1",
                            "title": "Discovery",
                            "score": 100,
                            "first-release-date": "2001-03-12",
                            "artist-credit": [{"name": "Daft Punk"}],
                        }
                    ]
                },
            )
        if host == "coverartarchive.org":
            return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})
        return httpx.Response(404)

    return httpx.Client(
        transport=httpx.MockTransport(handler), follow_redirects=True, headers={"User-Agent": enrich.USER_AGENT}
    )


def add(session, **kw):
    item = MediaItem(**kw)
    session.add(item)
    session.commit()
    return item


def test_game_match_sets_cover_and_keeps_snap_photo(session: Session, tmp_path):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    item = add(session, title="Marvel's Wolverine", platform="PS5", media_type="Games", image_url="/uploads/snap.jpg")
    session.add(ItemSource(item_id=item.id, source="snap", image_url="/uploads/snap.jpg"))
    session.commit()
    calls = []
    res = enrich.enrich_item(session, item.id, make_client(calls))
    assert res["status"] == "cover_set"
    session.refresh(item)
    assert item.image_url == f"/uploads/covers/{item.id}.jpg"
    assert item.year == 2023
    assert (tmp_path / "covers" / f"{item.id}.jpg").read_bytes() == IMG
    src = session.exec(select(ItemSource)).one()
    assert src.image_url == "/uploads/snap.jpg"
    assert any("co1" in c for c in calls) and not any("co2" in c for c in calls)  # PS5, not the PC entry


def test_no_match_keeps_snap_photo(session: Session):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    item = add(
        session, title="Totally Different Game", platform="PS5", media_type="Games", image_url="/uploads/snap.jpg"
    )
    res = enrich.enrich_item(session, item.id, make_client([]))
    assert res["status"] == "no_match"
    session.refresh(item)
    assert item.image_url == "/uploads/snap.jpg"


def test_other_platform_only_gives_the_cover_for_the_exact_title(session: Session):
    # Nothing on the item's own platform: the exact same title elsewhere still has the right cover (a wrong or
    # generic platform, 2026-11-28); a merely similar title on another platform stays no match.
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    exact = add(session, title="Marvel's Wolverine", platform="Nintendo Switch", media_type="Games")
    similar = add(session, title="Marvels Wolverine", platform="Nintendo Switch", media_type="Games")
    assert enrich.enrich_item(session, exact.id, make_client([]))["status"] == "cover_set"
    session.refresh(exact)
    assert exact.platform == "Nintendo Switch"
    assert enrich.enrich_item(session, similar.id, make_client([]))["status"] == "no_match"


def test_missing_key_is_skipped_quietly(session: Session, caplog):
    games = add(session, title="Marvel's Wolverine", platform="PS5", media_type="Games")
    movie = add(session, title="Dune", media_type="Movies")
    calls = []
    for it in (games, movie, games):
        res = enrich.enrich_item(session, it.id, make_client(calls))
        assert res["status"] == "skipped_no_key"
    assert calls == []  # no HTTP without a key
    assert sum("no API key for igdb" in r.message for r in caplog.records) == 1  # logged once
    session.refresh(games)
    assert games.image_url is None


def test_env_fallback_for_key(session: Session, monkeypatch):
    monkeypatch.setenv("TMDB_API_KEY", "a" * 32)
    item = add(session, title="Dune", media_type="Movies", year=2021)
    assert enrich.enrich_item(session, item.id, make_client([]))["status"] == "cover_set"


def test_movie_year_mismatch_rejected(session: Session):
    session.add(AppSettings(id=1, tmdb_api_key="k" * 32))
    item = add(session, title="Dune", media_type="Movies", year=1984)
    assert enrich.enrich_item(session, item.id, make_client([]))["status"] == "no_match"


def test_book_and_music_work_without_keys(session: Session):
    book = add(session, title="Dune", media_type="Books")
    music = add(session, title="Discovery", media_type="Music")
    assert enrich.enrich_item(session, book.id, make_client([]))["status"] == "cover_set"
    assert enrich.enrich_item(session, music.id, make_client([]))["status"] == "cover_set"
    session.refresh(music)
    assert music.year == 2001


def test_existing_cover_untouched(session: Session):
    item = add(session, title="Dune", media_type="Books", image_url="/uploads/covers/x.jpg")
    calls = []
    assert enrich.enrich_item(session, item.id, make_client(calls))["status"] == "has_cover"
    assert calls == []


def test_http_error_never_raises(session: Session):
    item = add(session, title="Dune", media_type="Books")
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    assert enrich.enrich_item(session, item.id, client)["status"] == "error"


def test_settings_keys_roundtrip_and_old_client_keeps_them(client, session):
    client.post("/api/settings/", json={"ai_provider": "litellm", "tmdb_api_key": " abc ", "igdb_client_id": "i"})
    s = client.get("/api/settings/").json()
    assert s["tmdb_api_key"] == "••••" and s["igdb_client_id"] == "i"  # short key: fully masked
    client.post("/api/settings/", json={"ai_provider": "litellm"})  # no cover fields sent
    client.post("/api/settings/", json={"ai_provider": "litellm", "tmdb_api_key": "••••"})  # unchanged form
    session.expire_all()
    assert enrich.Keys(session.get(AppSettings, 1)).tmdb == "abc"


def test_create_schedules_enrich_and_endpoints(client, monkeypatch):
    queued = []
    monkeypatch.setattr(enrich, "enrich_in_background", lambda i: queued.append(i))
    r = client.post("/api/media/", json={"title": "Dune", "media_type": "Books"})
    assert r.status_code == 200 and [str(q) for q in queued] == [r.json()["item_id"]]
    monkeypatch.setattr(enrich, "enrich_missing_in_background", lambda **kw: queued.append("all"))
    assert client.post("/api/media/enrich-missing").json()["status"] == "started"
    assert queued[-1] == "all"
    assert client.post("/api/media/00000000-0000-0000-0000-000000000000/enrich").status_code == 404


def test_platform_suffix_in_title_is_ignored(session: Session):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    item = add(session, title="Marvel's Wolverine PS5", platform="PS5", media_type="Games")
    assert enrich.search_title(item) == "Marvel's Wolverine"
    assert enrich.enrich_item(session, item.id, make_client([]))["status"] == "cover_set"


def test_shop_codes_in_title_are_ignored(session: Session):
    item = add(session, title="NSW2 ZELDA OCARINA OF TIME NL", platform="Switch 2", media_type="Games")
    assert enrich.search_title(item) == "ZELDA OCARINA OF TIME"
    item = add(
        session, title="The Legend of Zelda: Ocarina of Time (NL) - Switch 2", platform="Switch 2", media_type="Games"
    )
    assert enrich.search_title(item).startswith("The Legend of Zelda: Ocarina of Time")


def test_music_ambiguous_title_is_skipped(session: Session):
    item = add(session, title="Discovery", media_type="Music")
    body = {
        "release-groups": [
            {"id": "a", "title": "Discovery", "score": 100, "artist-credit": [{"name": "Daft Punk"}]},
            {"id": "b", "title": "Discovery", "score": 100, "artist-credit": [{"name": "Someone Else"}]},
        ]
    }
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    assert enrich.enrich_item(session, item.id, client)["status"] == "no_match"


def test_invoice_title_with_cover_is_renamed_without_download(session: Session):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    item = add(
        session,
        title="Marvel's Wolverine PS5",
        platform="PS5",
        media_type="Games",
        source="paperless",
        image_url="/uploads/covers/x.jpg",
    )
    assert enrich.needs_enrich(item)
    calls = []
    assert enrich.enrich_item(session, item.id, make_client(calls))["status"] == "renamed"
    session.refresh(item)
    assert (item.title, item.image_url) == ("Marvel's Wolverine", "/uploads/covers/x.jpg")
    assert not any("images.igdb.com" in c for c in calls)
    assert not enrich.needs_enrich(item)  # idempotent: the backfill skips it next time


def test_all_caps_invoice_title_gets_cover_and_clean_name(session: Session):
    session.add(AppSettings(id=1, tmdb_api_key="k" * 32))
    item = add(session, title="DUNE", media_type="Movies", source="paperless")
    assert enrich.enrich_item(session, item.id, make_client([]))["status"] == "cover_set"
    session.refresh(item)
    assert (item.title, item.normalized_title) == ("Dune", "dune")


def test_manual_and_music_titles_are_kept(session: Session):
    manual = add(session, title="Marvel's Wolverine PS5", platform="PS5", media_type="Games", source="manual")
    music = add(session, title="DISCOVERY", media_type="Music", source="paperless")
    assert not enrich.needs_name(manual) and not enrich.needs_name(music)


def test_parse_media_image_accepts_list_and_legacy_object():
    from unittest.mock import MagicMock, patch

    import ai_service

    def reply(text):
        r = MagicMock()
        r.choices = [MagicMock()]
        r.choices[0].message.content = text
        return r

    shelf = '```json\n{"items": [{"title": "Rush", "platform": "Blu-ray"}, {"title": ""}, {"title": "1917"}]}\n```'
    with patch.object(ai_service, "completion", return_value=reply(shelf)):
        assert [r.title for r in ai_service.parse_media_image(b"x")] == ["Rush", "1917"]
    with patch.object(ai_service, "completion", return_value=reply('{"title": "Gran Torino"}')):
        assert [r.title for r in ai_service.parse_media_image(b"x")] == ["Gran Torino"]


def test_background_enrichment_runs_one_at_a_time(monkeypatch):
    """Many queued items never run in parallel (each run holds a DB connection)."""
    import threading
    import time

    running, peak, done = [0], [0], threading.Event()
    lock = threading.Lock()

    def fake_one(item_id):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.01)
        with lock:
            running[0] -= 1
        if item_id == 19:
            done.set()

    monkeypatch.setattr(enrich, "_enrich_one", fake_one)
    for i in range(20):
        enrich._worker.submit(enrich._logged, enrich._enrich_one, i)
    assert done.wait(5)
    assert peak[0] == 1


def test_box_set_gets_collection_poster_and_keeps_title(session: Session):
    session.add(AppSettings(id=1, tmdb_api_key="k" * 32))
    title = "The Lord of the Rings: The Motion Picture Trilogy"
    item = add(session, title=title, platform="4K UHD Blu-ray", media_type="Movies", source="snap")
    calls = []
    assert enrich.enrich_item(session, item.id, make_client(calls))["status"] == "cover_set"
    assert any("/search/collection" in c and "query=The+Lord+of+the+Rings&" in c + "&" for c in calls)
    assert any(c.endswith("/lotr.jpg") for c in calls)  # exact series name, not the animated one
    session.refresh(item)
    assert item.title == title
    # films oldest first, unreleased dropped, all owned until the owner unchecks
    assert item.contents == [
        {"title": "The Fellowship of the Ring", "year": 2001, "owned": True},
        {"title": "The Two Towers", "year": 2002, "owned": True},
    ]


def test_fill_contents_for_box_set_that_already_has_a_cover(session: Session):
    session.add(AppSettings(id=1, tmdb_api_key="k" * 32))
    item = add(
        session,
        title="Bond 50: The Complete 22 Film Collection",
        media_type="Movies",
        image_url="/uploads/covers/b.jpg",
    )
    calls = []
    filled = enrich.fill_contents(session, item.id, make_client(calls))
    assert any("/3/collection/645" in c for c in calls)  # "Bond" matched inside "James Bond Collection"
    assert [c["title"] for c in filled.contents] == ["The Fellowship of the Ring", "The Two Towers"]
    single = add(session, title="Dune", media_type="Movies")
    assert enrich.fill_contents(session, single.id, make_client([])) is None


def test_collection_base():
    assert enrich.collection_base("Harry Potter: The Complete 8-Film Collection") == "Harry Potter"
    assert enrich.collection_base("Jurassic Park Trilogy") == "Jurassic Park"
    assert enrich.collection_base("Dune: Part Two") is None
    assert enrich.collection_base("James Bond 50 jaar collectie") == "James Bond"
    assert enrich.collection_base("Bond 50: The Complete 22 Film Collection") == "Bond"
    # numbered parts and year spans (2026-11-28)
    assert enrich.collection_base("Toy Story 1, 2 and 3") == "Toy Story"
    assert enrich.collection_base("Toy Story 1, 2 & 3") == "Toy Story"
    assert enrich.collection_base("007: 1979-2002") == "James Bond"
    assert enrich.collection_base("Gran Turismo 5") is None
    assert enrich.collection_base("Blade Runner 2049") is None


def test_collection_base_keeps_the_whole_series_name():
    cb = enrich.collection_base
    assert cb("Mission: Impossible 6-Movie Collection") == "Mission: Impossible"
    assert cb("Fantastic 4 Collection") == "Fantastic 4"
    assert cb("Fast & Furious 8-Film Collection") == "Fast & Furious"
    assert cb("Sherlock Holmes & Sherlock Holmes: A Game of Shadows - 2-Film Collection") == "Sherlock Holmes"
    assert cb("Kill Bill Vol. 1 & 2") == "Kill Bill"
    assert cb("The Godfather Trilogy 1972-1990") == "The Godfather"
    assert cb("Rocky I-VI") == "Rocky"
    assert cb("The Lord of the Rings: The Motion Picture Trilogy") == "The Lord of the Rings"


def test_box_films_keeps_what_a_dated_or_numbered_box_names():
    films = [{"title": t, "year": y, "owned": True} for t, y in (("A", 1977), ("B", 1979), ("C", 2002), ("D", 2006))]
    assert [f["title"] for f in enrich.box_films(films, "007: 1979-2002")] == ["B", "C"]
    assert [f["title"] for f in enrich.box_films(films, "Toy Story 1, 2 and 3")] == ["A", "B", "C"]
    assert [f["title"] for f in enrich.box_films(films, "Iron Man 1-3")] == ["A", "B", "C"]
    # parts that do not start at 1 are not release positions ("Star Wars 4-6"): keep all, the owner unchecks
    assert enrich.box_films(films, "Star Wars 4-6") == films
    assert enrich.box_films(films, "Iron Man 2-3") == films
    assert enrich.box_films(films, "James Bond Collection") == films
    assert enrich.box_films(films, "X: 1950-1960") == films  # names nothing we know: keep all


def test_comic_invoice_title_finds_open_library_by_subtitle(session: Session):
    """'TMNT THE LAST RONIN HC': OL knows 'TMNT' only spelled out and keeps the story in the subtitle."""
    queries = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "openlibrary.org":
            q = req.url.params["q"]
            queries.append(q)
            if "TMNT" in q:
                return httpx.Response(200, json={"docs": []})
            return httpx.Response(
                200,
                json={
                    "docs": [
                        {
                            "title": "Teenage Mutant Ninja Turtles",
                            "subtitle": "The Last Ronin II: Re-Evolution",
                            "cover_i": 2,
                        },
                        {
                            "title": "Teenage Mutant Ninja Turtles",
                            "subtitle": "The Last Ronin",
                            "first_publish_year": 2022,
                            "cover_i": 1,
                        },
                        {"title": "Teenage Mutant Ninja Turtles", "cover_i": 3},
                    ]
                },
            )
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    item = add(session, title="TMNT THE LAST RONIN HC", media_type="Books", source="paperless")
    assert enrich.enrich_item(session, item.id, client)["status"] == "cover_set"
    assert queries == ["TMNT THE LAST RONIN", "THE LAST RONIN"]
    session.refresh(item)
    assert item.title == "Teenage Mutant Ninja Turtles: The Last Ronin"


def test_magic_card_gets_scryfall_image(session: Session):
    asked = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.scryfall.com":
            asked.append(req.url.params["exact"])
            if req.url.params["exact"] == "Jill, Shiva's Dominant":  # double-faced: image on the faces
                return httpx.Response(
                    200, json={"card_faces": [{"image_uris": {"normal": "https://cards.scryfall.io/j.jpg"}}]}
                )
            if req.url.params["exact"] == "Tifa, Martial Artist":
                return httpx.Response(200, json={"image_uris": {"normal": "https://cards.scryfall.io/t.jpg"}})
            return httpx.Response(404, json={"object": "error"})
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    tifa = add(session, title="Tifa, Martial Artist (V.1)", media_type="Collectibles", source="paperless")
    jill = add(
        session, title="Jill, Shiva's Dominant // Shiva, Warden of Ice", media_type="Collectibles", source="paperless"
    )
    pika = add(session, title="Pikachu VMAX", media_type="Collectibles", source="paperless")
    assert enrich.enrich_item(session, tifa.id, client)["status"] == "cover_set"
    assert enrich.enrich_item(session, jill.id, client)["status"] == "cover_set"
    assert enrich.enrich_item(session, pika.id, client)["status"] == "no_match"
    assert asked == ["Tifa, Martial Artist", "Jill, Shiva's Dominant", "Pikachu VMAX"]
    session.refresh(tifa)
    assert tifa.title == "Tifa, Martial Artist (V.1)"


def test_parse_snap_json_ignores_chat_text_and_rejects_bad_items():
    import ai_service

    ans = 'Here: {"items": [{"title": "Rush"}]} Sources: [1] tmdb.org {see}'
    assert [r.title for r in ai_service.parse_snap_json(ans)] == ["Rush"]
    with pytest.raises(ValueError):
        ai_service.parse_snap_json('{"items": "Rush"}')


def test_invoice_noise_variants_are_cleaned_and_renamed(session: Session):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    cases = [
        ("Pikmin 4 Nintendo Switch", "Switch", "Pikmin 4"),
        ("Nintendo Fire Emblem Engage (Switch)", "Switch", "Fire Emblem Engage"),
        ("Nintendo Metroid Dread Standard Edition", "Switch", "Metroid Dread"),
        ("NSW HAC POKEMON LEGENDS Z-A HOL", "Switch", "Pokémon Legends: Z-A"),
        ("Call of Duty®: WWII", "PS4", "Call of Duty: WWII"),
        ("EA Sports F1 25 - PS5", "PS5", "F1 25"),
    ]
    igdb_catalog = {
        "Pikmin 4": ("Pikmin 4", "Nintendo Switch"),
        "Fire Emblem Engage": ("Fire Emblem Engage", "Nintendo Switch"),
        "Metroid Dread": ("Metroid Dread", "Nintendo Switch"),
        "POKEMON LEGENDS Z-A": ("Pokémon Legends: Z-A", "Nintendo Switch"),
        "Call of Duty: WWII": ("Call of Duty: WWII", "PlayStation 4"),
        "F1 25": ("F1 25", "PlayStation 5"),
    }

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if req.url.host == "api.igdb.com":
            body = req.content.decode()
            q = body.split('search "', 1)[1].split('"', 1)[0]
            hit = igdb_catalog.get(q)
            if not hit:
                return httpx.Response(200, json=[])
            return httpx.Response(
                200,
                json=[{"name": hit[0], "cover": {"image_id": "co1"}, "platforms": [{"name": hit[1]}]}],
            )
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    for raw_title, plat, expected_name in cases:
        item = add(session, title=raw_title, platform=plat, media_type="Games", source="paperless")
        assert enrich.needs_name(item), raw_title
        res = enrich.enrich_item(session, item.id, client)
        assert res["status"] == "cover_set", raw_title
        session.refresh(item)
        assert item.title == expected_name


def test_book_with_edition_subtitle_falls_back_to_base_title(session: Session):
    queries = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "openlibrary.org":
            q = req.url.params["q"]
            queries.append(q)
            if ":" in q:
                return httpx.Response(200, json={"docs": []})
            return httpx.Response(200, json={"docs": [{"title": "The Hobbit", "cover_i": 14627509}]})
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    item = add(session, title="The Hobbit Graphic Novel: Revised and Expanded", media_type="Books", source="paperless")
    assert enrich.enrich_item(session, item.id, client)["status"] == "cover_set"
    assert len(queries) == 2 and queries[-1] == "The Hobbit"


def test_sheets_sync_schedules_enrich(client, monkeypatch):
    queued = []
    monkeypatch.setattr(enrich, "enrich_in_background", lambda i: queued.append(i))
    client.post("/api/settings/", json={"ai_provider": "litellm", "google_sheet_url": "https://example.com/sheet.csv"})

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"Title,Platform,Category\nDune,Physical,Books\n"

    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **kw: _Resp())
    r = client.post("/api/sync/sheets")
    assert r.status_code == 200
    assert len(queued) == 1


def test_book_ignores_reprint_year_and_falls_back_to_apple_and_kb(session: Session):
    def handler(req: httpx.Request) -> httpx.Response:
        host = req.url.host
        if host == "openlibrary.org":
            q = req.url.params["q"]
            if q == "Cooking for Geeks":
                return httpx.Response(
                    200,
                    json={
                        "docs": [
                            {
                                "title": "Cooking for Geeks",
                                "author_name": ["Jeff Potter"],
                                "first_publish_year": 2010,
                                "cover_i": 6451978,
                            }
                        ]
                    },
                )
            return httpx.Response(200, json={"docs": []})
        if host == "itunes.apple.com":
            term = req.url.params["term"]
            if "Ottolenghi" in term:
                return httpx.Response(
                    200,
                    json={
                        "results": [
                            {
                                "trackName": "Ottolenghi COMFORT",
                                "artistName": "Yotam Ottolenghi",
                                "artworkUrl100": "https://is1-ssl.mzstatic.com/image/100x100bb.jpg",
                            }
                        ]
                    },
                )
            return httpx.Response(200, json={"results": []})
        if host == "jsru.kb.nl":
            xml = (
                '<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/">'
                "<srw:records><srw:record><srw:recordData>"
                "<dc:title>Stoofbijbel</dc:title><dc:creator>Julius Jaspers</dc:creator>"
                "<dc:identifier>9789048847068</dc:identifier>"
                "</srw:recordData></srw:record></srw:records></srw:searchRetrieveResponse>"
            )
            return httpx.Response(200, text=xml)
        if host == "cover.biblion.nl":
            return httpx.Response(200, content=IMG * 100, headers={"content-type": "image/jpeg"})
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    # 1. Reprint year (2015 vs 2010) still matches on Open Library
    geek = add(session, title="Cooking for Geeks", creator="Jeff Potter", year=2015, media_type="Books")
    assert enrich.enrich_item(session, geek.id, client)["status"] == "cover_set"

    # 2. Apple Books fallback + creator disambiguation
    comfort = add(session, title="Ottolenghi Comfort", creator="Yotam Ottolenghi", year=2024, media_type="Books")
    assert enrich.enrich_item(session, comfort.id, client)["status"] == "cover_set"

    # 3. Dutch library (KB SRU + Biblion) fallback
    stoof = add(session, title="Stoofbijbel", creator="Julius Jaspers", year=2016, media_type="Books")
    assert enrich.enrich_item(session, stoof.id, client)["status"] == "cover_set"


def test_ambiguous_short_book_without_creator_is_skipped(session: Session):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "openlibrary.org":
            return httpx.Response(
                200,
                json={
                    "docs": [
                        {"title": "Jerusalem", "author_name": ["Simon Sebag-Montefiore"], "cover_i": 1},
                        {"title": "Jerusalem", "author_name": ["Yotam Ottolenghi"], "cover_i": 2},
                    ]
                },
            )
        if req.url.host == "itunes.apple.com":
            return httpx.Response(200, json={"results": []})
        if req.url.host == "jsru.kb.nl":
            return httpx.Response(200, text="<searchRetrieveResponse/>")
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    ambig = add(session, title="Jerusalem", media_type="Books")
    assert enrich.enrich_item(session, ambig.id, client)["status"] == "no_match"

    clear = add(session, title="Jerusalem", creator="Yotam Ottolenghi", media_type="Books")
    client_ok = httpx.Client(
        transport=httpx.MockTransport(
            lambda r: (
                handler(r)
                if r.url.host == "openlibrary.org"
                else httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})
            )
        ),
        headers={"User-Agent": enrich.USER_AGENT},
    )
    assert enrich.enrich_item(session, clear.id, client_ok)["status"] == "cover_set"


def test_game_remaster_port_year_and_keyshop_noise(session: Session):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    catalog = {
        "Metroid Prime Remastered": ("Metroid Prime Remastered", 2023, "Nintendo Switch"),
        "LEGO Harry Potter Collection": ("LEGO Harry Potter Collection", 2016, "Nintendo Switch"),
        "World of Warcraft: MidNight": ("World of Warcraft: Midnight", 2026, "PC"),
    }

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if req.url.host == "api.igdb.com":
            body = req.content.decode()
            q = body.split('search "', 1)[1].split('"', 1)[0]
            hit = catalog.get(q)
            if not hit:
                return httpx.Response(200, json=[])
            ts = 1476748800 if hit[1] == 2016 else 1675814400
            return httpx.Response(
                200,
                json=[
                    {
                        "name": hit[0],
                        "first_release_date": ts,
                        "cover": {"image_id": "co1"},
                        "platforms": [{"name": hit[2]}],
                    }
                ],
            )
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    remaster = add(session, title="Metroid Prime Remastered", platform="Nintendo Switch", year=2023, media_type="Games")
    port = add(session, title="LEGO Harry Potter Collection", platform="Nintendo Switch", year=2018, media_type="Games")
    wow = add(
        session,
        title="World of Warcraft: MidNight Epic Edition EU PC Battle.net Altergift",
        platform="PC",
        media_type="Games",
        source="paperless",
    )
    assert enrich.enrich_item(session, remaster.id, client)["status"] == "cover_set"
    assert enrich.enrich_item(session, port.id, client)["status"] == "cover_set"
    assert enrich.enrich_item(session, wow.id, client)["status"] == "cover_set"
    session.refresh(wow)
    assert wow.title == "World of Warcraft: Midnight"


def test_rating_and_summary_extracted_and_refreshable(session: Session):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if req.url.host == "api.igdb.com":
            return httpx.Response(
                200,
                json=[
                    {
                        "name": "Metroid Prime Remastered",
                        "aggregated_rating": 93.6,
                        "summary": "Critically-acclaimed first-person adventure.",
                        "cover": {"image_id": "co1"},
                        "platforms": [{"name": "Nintendo Switch"}],
                    }
                ],
            )
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    # Existing item with cover already set: refresh_meta=True fills rating and summary without re-downloading cover
    item = add(
        session,
        title="Metroid Prime Remastered",
        platform="Nintendo Switch",
        media_type="Games",
        source="snap",  # a manual item is not refreshed (owner_chose)
        image_url="/uploads/covers/existing.jpg",
    )
    assert enrich.enrich_item(session, item.id, client)["status"] == "has_cover"
    assert enrich.enrich_item(session, item.id, client, refresh_meta=True)["status"] == "has_cover"
    session.refresh(item)
    assert item.rating == 94
    assert item.summary == "Critically-acclaimed first-person adventure."


def test_tv_season_and_collection_fixes(session: Session):
    session.add(AppSettings(id=1, tmdb_api_key="k" * 32))

    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path.endswith("/search/tv"):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": 1399,
                            "name": "Game of Thrones",
                            "poster_path": "/got.jpg",
                            "vote_average": 8.4,
                            "vote_count": 1000,
                            "overview": "Seven noble families fight.",
                        }
                    ]
                },
            )
        if path.endswith("/tv/1399/season/5"):
            return httpx.Response(200, json={"poster_path": "/got_s5.jpg", "overview": "Season 5 overview."})
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    got5 = add(session, title="Game of Thrones: Season 5", platform="Blu-ray", year=2015, media_type="Movies")
    assert enrich.enrich_item(session, got5.id, client)["status"] == "cover_set"
    session.refresh(got5)
    assert got5.rating == 84
    assert got5.summary == "Season 5 overview."
    assert got5.external_url == "https://www.themoviedb.org/tv/1399/season/5"

    assert enrich.collection_base("The Complete Toy Story Collection") == "Toy Story"
    assert enrich.collection_base("Iron Man 1-3") == "Iron Man"
    assert (
        enrich.collection_base("Sherlock Holmes & Sherlock Holmes: A Game of Shadows - 2-Film Collection")
        == "Sherlock Holmes"
    )


def test_rename_merges_into_the_snapped_item(session: Session):
    # "EA Sports F1 25 - PS5" from an invoice missed the snapped "F1 25"; after the rename it is folded into it.
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    snapped = add(
        session, title="Marvel's Wolverine", platform="PS5", media_type="Games", image_url="/uploads/snap.jpg"
    )
    session.add(ItemSource(item_id=snapped.id, source="snap", image_url="/uploads/snap.jpg"))
    bought = add(
        session,
        title="Marvel's Wolverine PS5",
        platform="PS5",
        media_type="Games",
        source="paperless",
        purchase_price=59.99,
        image_url="/uploads/covers/x.jpg",
    )
    session.add(ItemSource(item_id=bought.id, source="paperless", external_ref="paperless:313:0", purchase_price=59.99))
    session.commit()
    bought_id = bought.id
    result = enrich.enrich_item(session, bought_id, make_client([]))
    assert result["status"] == "merged" and result["into"] == str(snapped.id)
    assert session.get(MediaItem, bought_id) is None
    session.refresh(snapped)
    assert snapped.purchase_price == 59.99
    sources = session.exec(select(ItemSource).where(ItemSource.item_id == snapped.id)).all()
    assert sorted(s.source for s in sources) == ["paperless", "snap"]


def test_rename_keeps_a_digital_copy_apart(session: Session):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    disc = add(session, title="Marvel's Wolverine", platform="PS5", media_type="Games")
    bought = add(
        session,
        title="Marvel's Wolverine PS5",
        platform="PS5",
        media_type="Games",
        completeness="digital",
        account="PlayStation Store",
        image_url="/uploads/covers/x.jpg",
    )
    assert enrich.enrich_item(session, bought.id, make_client([]))["status"] != "merged"
    assert session.get(MediaItem, bought.id) and session.get(MediaItem, disc.id)


def test_sweep_uploads_removes_only_old_unreferenced_files(session: Session, tmp_path, monkeypatch):
    import os
    import time

    monkeypatch.setattr(covers, "UPLOAD_DIR", str(tmp_path))
    (tmp_path / "covers").mkdir()
    old = time.time() - 48 * 3600

    def make(rel: str, mtime: float) -> None:
        p = tmp_path / rel
        p.write_bytes(b"x")
        os.utime(p, (mtime, mtime))

    make("orphan.jpg", old)
    make("kept.jpg", old)
    make("young.jpg", time.time())
    make("covers/orphan.jpg", old)
    session.add(MediaItem(title="A", image_url="/uploads/kept.jpg"))
    session.commit()

    assert enrich.sweep_uploads(session) == 2
    assert sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()) == [
        "kept.jpg",
        "young.jpg",
    ]


def test_all_caps_title_needs_a_name_only_until_a_cover_was_fetched():
    item = MediaItem(title="DOOM", source="paperless", media_type="Games", image_url="/uploads/covers/x.jpg")
    assert not enrich.needs_name(item)
    item.image_url = None
    assert enrich.needs_name(item)


def test_tmdb_same_title_prefers_the_most_voted():
    """Live data 2026-11-26: without a year, "The Avengers" picked the 1961 series TMDB lists first."""
    results = [
        {
            "media_type": "tv",
            "id": 1,
            "name": "The Avengers",
            "first_air_date": "1961-01-07",
            "poster_path": "/tv.jpg",
            "vote_count": 300,
        },
        {
            "media_type": "movie",
            "id": 2,
            "title": "The Avengers",
            "release_date": "2012-04-25",
            "poster_path": "/film.jpg",
            "vote_count": 30000,
        },
    ]
    client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"results": results})))
    keys = enrich.Keys(AppSettings(id=1, tmdb_api_key="k" * 32))

    _, year, name, meta = enrich._tmdb(client, MediaItem(title="The Avengers", media_type="Movies"), keys)
    assert (year, meta["external_url"]) == (2012, "https://www.themoviedb.org/movie/2")
    # a known year still decides
    _, year, _, _ = enrich._tmdb(client, MediaItem(title="The Avengers", media_type="Movies", year=1961), keys)
    assert year == 1961


def test_digit_sequel_finds_the_roman_numeral_entry(session: Session):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if req.url.host == "api.igdb.com":
            game = {
                "name": "Diablo III",
                "cover": {"image_id": "d3"},
                "platforms": [{"name": "PC (Microsoft Windows)", "abbreviation": "PC"}],
            }
            return httpx.Response(200, json=[game])
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    item = add(session, title="Diablo 3", platform="PC", media_type="Games")
    assert enrich.enrich_item(session, item.id, client)["status"] == "cover_set"


def test_music_title_with_artist_prefix_is_split_and_the_artist_kept(session: Session):
    queries = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "musicbrainz.org":
            q = req.url.params["query"]
            queries.append(q)
            if q != 'releasegroup:"Powerslave" AND artist:"Iron Maiden"':
                return httpx.Response(200, json={"release-groups": []})
            credit = [{"name": "Iron Maiden", "joinphrase": ""}]
            rg = {
                "id": "p",
                "title": "Powerslave",
                "score": 100,
                "first-release-date": "1984-09-03",
                "artist-credit": credit,
            }
            return httpx.Response(200, json={"release-groups": [rg]})
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    item = add(session, title="Iron Maiden - Powerslave", media_type="Music")
    assert enrich.enrich_item(session, item.id, client)["status"] == "cover_set"
    session.refresh(item)
    assert item.creator == "Iron Maiden" and item.title == "Iron Maiden - Powerslave" and item.year == 1984
    assert queries[0] == 'releasegroup:"Iron Maiden - Powerslave"'  # the title as is first


def test_rate_limit_is_retried_with_backoff_and_a_miss_is_logged(session: Session, monkeypatch, caplog):
    sleeps = []
    monkeypatch.setattr(lookup_http.time, "sleep", sleeps.append)
    answers = iter([503, 503, 200])

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "musicbrainz.org":
            code = next(answers)
            return httpx.Response(code, json={"release-groups": []} if code == 200 else {})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    item = add(session, title="Unknown Album", media_type="Music")
    with caplog.at_level("INFO", logger="media_tracker.enrich"):
        assert enrich.enrich_item(session, item.id, client)["status"] == "no_match"
    assert sleeps == [2, 4]
    assert any("no match for 'Unknown Album'" in r.message for r in caplog.records)


def test_music_split_also_when_the_prefix_is_the_known_artist_and_format_tags_are_dropped(session: Session):
    hits = {
        'releasegroup:"Powerslave" AND artist:"Iron Maiden"': "Powerslave",
        'releasegroup:"Brothers in Arms" AND artist:"Dire Straits"': "Brothers in Arms",
    }

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "musicbrainz.org":
            name = hits.get(req.url.params["query"])
            groups = [{"id": name, "title": name, "score": 100, "artist-credit": [{"name": "x"}]}] if name else []
            return httpx.Response(200, json={"release-groups": groups})
        return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})

    client = httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})
    maiden = add(session, title="Iron Maiden - Powerslave", media_type="Music", creator="Iron Maiden")
    lp = add(session, title="Brothers in Arms (2-LP)", media_type="Music", creator="Dire Straits")
    other = add(session, title="Someone - Powerslave", media_type="Music", creator="Iron Maiden")
    assert enrich.enrich_item(session, maiden.id, client)["status"] == "cover_set"
    assert enrich.enrich_item(session, lp.id, client)["status"] == "cover_set"
    assert enrich.enrich_item(session, other.id, client)["status"] == "no_match"  # head is not the known artist


def _age(path, hours=48):
    import os
    import time

    t = time.time() - hours * 3600
    os.utime(path, (t, t))


def test_sweep_uploads_does_nothing_without_items(session: Session, tmp_path):
    """A fresh or wrong database (DATABASE_URL missing) references nothing; it must not wipe uploads/ (2026-11-28)."""
    (tmp_path / "a.jpg").write_bytes(b"x")
    _age(tmp_path / "a.jpg")
    assert enrich.sweep_uploads(session) == 0
    assert (tmp_path / "a.jpg").exists()


def test_sweep_uploads_refuses_to_delete_most_of_the_folder(session: Session, tmp_path):
    for i in range(60):
        p = tmp_path / f"{i}.jpg"
        p.write_bytes(b"x")
        _age(p)
    add(session, title="A", image_url="/uploads/0.jpg")
    assert enrich.sweep_uploads(session) == 0
    assert len(list(tmp_path.glob("*.jpg"))) == 60
    # a normal share (60 of 200 files) still goes
    for i in range(60, 200):
        p = tmp_path / f"{i}.jpg"
        p.write_bytes(b"x")
    session.add_all(MediaItem(title=f"T{i}", image_url=f"/uploads/{i}.jpg") for i in range(60, 200))
    session.commit()
    assert enrich.sweep_uploads(session) == 59


class _Reuse:
    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, *a):
        return False


def test_backfill_continues_after_one_item_fails(session: Session, monkeypatch):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    a = add(session, title="MARVEL'S WOLVERINE PS5", platform="PS5", media_type="Games", source="paperless")
    b = add(session, title="MARVEL'S WOLVERINE PS5", platform="PS5", media_type="Games", source="paperless")
    real = enrich.merge_into_existing
    boom = []

    def flaky(sess, item):
        if not boom:
            boom.append(item.id)
            raise RuntimeError("stale")
        return real(sess, item)

    monkeypatch.setattr(enrich, "merge_into_existing", flaky)
    monkeypatch.setattr(enrich, "_session", lambda: _Reuse(session))
    monkeypatch.setattr(lookup_http, "new_client", lambda: make_client([]))
    enrich._enrich_all()
    covers = [session.get(MediaItem, i.id).image_url for i in (a, b)]
    assert len(boom) == 1 and sum(1 for c in covers if c) == 1  # the failed one skipped, the other done


def test_enrich_item_save_failure_returns_error_and_keeps_session_usable(session: Session, monkeypatch):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    item = add(session, title="MARVEL'S WOLVERINE PS5", platform="PS5", media_type="Games", source="paperless")

    def boom(sess, it):
        raise RuntimeError("stale")

    monkeypatch.setattr(enrich, "merge_into_existing", boom)
    assert enrich.enrich_item(session, item.id, make_client([]))["status"] == "error"
    assert session.get(MediaItem, item.id) is not None


def test_failed_cover_download_does_not_leave_box_contents_behind(session: Session, monkeypatch):
    session.add(AppSettings(id=1, tmdb_api_key="k" * 32))
    item = add(session, title="The Lord of the Rings: The Motion Picture Trilogy", media_type="Movies", source="snap")

    def no_image(*a, **kw):
        raise ValueError("not a usable image")

    monkeypatch.setattr(enrich, "_download", no_image)
    assert enrich.enrich_item(session, item.id, make_client([]))["status"] == "error"
    session.commit()  # the next request on the shared session must not save a half result
    session.refresh(item)
    assert not item.contents


def _igdb_returning(names):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        return httpx.Response(
            200, json=[{"name": n, "cover": {"image_id": f"c{i}"}, "platforms": []} for i, n in enumerate(names)]
        )

    return httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})


@pytest.mark.parametrize(
    "query, results, want",
    [
        ("Uncharted 4", ["Uncharted 4: A Thief's End", "Uncharted: Drake's Fortune"], "Uncharted 4: A Thief's End"),
        ("The Witcher 3", ["The Witcher 3: Wild Hunt", "The Witcher"], "The Witcher 3: Wild Hunt"),
        ("Halo 3", ["Halo 3: ODST", "Halo 3"], "Halo 3"),  # exact wins over the subtitle
        ("Halo 3", ["Halo 3: ODST", "Halo 2"], "Halo 3: ODST"),  # nothing exact: the subtitled one
        ("Halo", ["Halo: Combat Evolved"], None),  # no sequel number, no subtitle guess
    ],
)
def test_igdb_accepts_a_subtitle_after_a_sequel_number_only_without_exact(query, results, want):
    hit = enrich._igdb(
        _igdb_returning(results),
        MediaItem(title=query, media_type="Games"),
        enrich.Keys(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec")),
    )
    assert (hit[2] if hit else None) == want


def test_owner_chosen_items_are_not_refreshed_for_score_or_synopsis():
    """A picked or uploaded cover (versioned name) keeps what the owner set; a UI-made item still gets filled."""
    import uuid

    uid = uuid.uuid4()
    picked = MediaItem(
        title="A", media_type="Games", source="paperless", image_url=f"/uploads/covers/{uid}-1764300000.jpg"
    )
    plain = MediaItem(title="A", media_type="Games", source="paperless", image_url=f"/uploads/covers/{uid}.jpg")
    manual = MediaItem(title="A", media_type="Games", source="manual", image_url=f"/uploads/covers/{uid}.jpg")
    assert not enrich.needs_meta(picked)
    assert enrich.needs_meta(plain) and enrich.needs_meta(manual)
    assert not enrich.needs_enrich(picked, refresh_meta=True)
