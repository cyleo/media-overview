"""Manual cover search: candidates for a free query, pick one, or upload an own image (2026-11-28)."""

import os
import time

import httpx
import pytest
from sqlmodel import Session

import covers
import enrich
import lookup_games
import lookup_http
from models import AppSettings, ItemSource, MediaItem

IMG = b"\xff\xd8\xff fake jpeg"


@pytest.fixture(autouse=True)
def _fast(monkeypatch):
    monkeypatch.setattr(lookup_http, "MIN_INTERVAL", {})
    lookup_games._igdb_token.clear()
    for k in ("TMDB_API_KEY", "IGDB_CLIENT_ID", "IGDB_CLIENT_SECRET"):
        monkeypatch.delenv(k, raising=False)


def mock_client(calls):
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(str(req.url))
        host = req.url.host
        if host == "id.twitch.tv":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if host == "api.igdb.com":
            return httpx.Response(
                200,
                json=[
                    {
                        "name": "Gran Turismo 5",
                        "first_release_date": 1290470400,
                        "cover": {"image_id": "gt5"},
                        "platforms": [{"name": "PlayStation 3", "abbreviation": "PS3"}],
                        "url": "https://igdb/gt5",
                    },
                    {
                        "name": "Gran Turismo",
                        "cover": {"image_id": "gtpsp"},
                        "platforms": [{"name": "PlayStation Portable", "abbreviation": "PSP"}],
                    },
                    {"name": "No cover", "platforms": []},
                ],
            )
        if host == "musicbrainz.org":
            return httpx.Response(
                200,
                json={
                    "release-groups": [
                        {
                            "id": "rg1",
                            "title": "Private Investigations",
                            "score": 70,
                            "first-release-date": "2005",
                            "artist-credit": [{"name": "Dire Straits", "joinphrase": " & "}, {"name": "Mark Knopfler"}],
                        },
                        {"id": "rg2", "title": "Other", "score": 20, "artist-credit": []},
                    ]
                },
            )
        if host in ("images.igdb.com", "coverartarchive.org", "is1-ssl.mzstatic.com"):
            return httpx.Response(200, content=IMG, headers={"content-type": "image/jpeg"})
        if host == "openlibrary.org":
            return httpx.Response(200, json={"docs": []})
        if host == "itunes.apple.com":
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "trackName": "Ottolenghi Comfort",
                            "artistName": "Yotam Ottolenghi",
                            "artworkUrl100": "https://is1-ssl.mzstatic.com/a/100x100bb.jpg",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})


def _item(session, **kw):
    item = MediaItem(**kw)
    session.add(item)
    session.commit()
    return item


def test_game_search_lists_every_platform_and_skips_entries_without_a_cover(session: Session):
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    item = _item(session, title="Gran Turismo Platinum", media_type="Games", platform="PS3")
    found = enrich.search_covers(session, item, "gran turismo", mock_client([]))
    assert [c["title"] for c in found] == ["Gran Turismo 5", "Gran Turismo"]
    assert found[0]["year"] == 2010 and found[0]["source"] == "IGDB"


def test_music_search_takes_weaker_scores_and_names_the_artist(session: Session):
    item = _item(session, title="Private Investigations", media_type="Music")
    found = enrich.search_covers(session, item, "Private Investigations", mock_client([]))
    assert [(c["title"], c["creator"]) for c in found] == [("Private Investigations", "Dire Straits & Mark Knopfler")]
    assert found[0]["image_url"] == "https://coverartarchive.org/release-group/rg1/front-500"


def test_book_search_falls_back_to_apple_books(session: Session):
    item = _item(session, title="Ottolenghi Comfort", media_type="Books")
    found = enrich.search_covers(session, item, "Ottolenghi Comfort", mock_client([]))
    assert found[0]["source"] == "Apple Books" and found[0]["image_url"].endswith("600x600bb.jpg")
    assert len(found) == 1  # the same cover from the nl and gb store counts once


def test_pick_sets_a_new_cover_file_and_optionally_the_title(session: Session):
    item = _item(
        session,
        title="Gran Turismo Platinum",
        media_type="Games",
        platform="PS3",
        source="paperless",
        image_url=f"{enrich.COVER_PREFIX}old.jpg",
        external_url="https://wrong",
    )
    choice = {
        "title": "Gran Turismo 5",
        "image_url": "https://images.igdb.com/igdb/image/upload/t_cover_big/gt5.jpg",
        "year": 2010,
        "external_url": "https://igdb/gt5",
        "use_title": True,
    }
    enrich.pick_cover(session, item, choice, mock_client([]))
    assert item.title == "Gran Turismo 5" and item.source == "manual" and item.year == 2010
    assert item.external_url == "https://igdb/gt5"
    name = item.image_url.removeprefix(enrich.COVER_PREFIX)
    assert name.startswith(f"{item.id}-") and os.path.exists(os.path.join(covers.UPLOAD_DIR, "covers", name))


def test_pick_without_use_title_keeps_the_title(session: Session):
    item = _item(session, title="Syndicate", media_type="Games", year=1993)
    enrich.pick_cover(
        session,
        item,
        {"title": "Syndicate (2012)", "image_url": "https://images.igdb.com/x.jpg", "year": 2012},
        mock_client([]),
    )
    assert item.title == "Syndicate" and item.year == 1993


@pytest.mark.parametrize(
    "url",
    [
        "http://images.igdb.com/x.jpg",
        "https://10.0.0.5/x.jpg",
        "https://images.igdb.com.evil.net/x.jpg",
        "file:///etc/passwd",
        "",
    ],
)
def test_pick_refuses_images_from_outside_the_cover_sites(session: Session, url):
    item = _item(session, title="X", media_type="Games")
    with pytest.raises(ValueError):
        enrich.pick_cover(session, item, {"title": "X", "image_url": url}, mock_client([]))


def test_own_photo_stays_as_source_photo_and_survives_the_sweep(session: Session):
    item = _item(session, title="Ottolenghi Comfort", media_type="Books", image_url="/uploads/snap.jpg")
    session.add(ItemSource(item_id=item.id, source="snap"))
    session.commit()
    os.makedirs(covers.UPLOAD_DIR, exist_ok=True)
    photo = os.path.join(covers.UPLOAD_DIR, "snap.jpg")
    open(photo, "wb").write(IMG)
    old = time.time() - 48 * 3600
    os.utime(photo, (old, old))
    enrich.pick_cover(
        session, item, {"title": "x", "image_url": "https://is1-ssl.mzstatic.com/a/600x600bb.jpg"}, mock_client([])
    )
    assert item.image_url.startswith(enrich.COVER_PREFIX)
    assert os.path.exists(photo)  # sweep_uploads ran inside pick_cover


def test_api_search_pick_and_upload(client, session: Session, monkeypatch):
    monkeypatch.setattr(lookup_http, "new_client", lambda: mock_client([]))
    session.add(AppSettings(id=1, igdb_client_id="id", igdb_client_secret="sec"))
    item = _item(session, title="Gran Turismo Platinum", media_type="Games", platform="PSP")

    r = client.get(f"/api/media/{item.id}/cover-search", params={"q": "gran turismo"})
    assert r.status_code == 200 and r.json()[1]["title"] == "Gran Turismo"
    r = client.post(f"/api/media/{item.id}/cover", json={**r.json()[1], "use_title": True})
    assert r.status_code == 200 and r.json()["title"] == "Gran Turismo"
    assert (
        client.post(f"/api/media/{item.id}/cover", json={"title": "x", "image_url": "https://evil/x.jpg"}).status_code
        == 400
    )

    r = client.post(f"/api/media/{item.id}/cover/upload", files={"file": ("c.png", b"\x89PNG data", "image/png")})
    assert r.status_code == 200 and r.json()["image_url"].endswith(".png")
    bad = client.post(f"/api/media/{item.id}/cover/upload", files={"file": ("c.gif", b"GIF", "image/gif")})
    assert bad.status_code == 400

    stored = os.path.join(covers.UPLOAD_DIR, "covers", r.json()["image_url"].removeprefix(enrich.COVER_PREFIX))
    assert client.delete(f"/api/media/{item.id}").status_code == 200
    assert not os.path.exists(stored)


def test_search_without_igdb_key_says_so(client, session: Session, monkeypatch):
    monkeypatch.setattr(lookup_http, "new_client", lambda: mock_client([]))
    item = _item(session, title="X", media_type="Games")
    r = client.get(f"/api/media/{item.id}/cover-search", params={"q": "x"})
    assert r.status_code == 400 and "igdb" in r.json()["detail"]


def _redirecting(routes):
    """routes: {url: (status, headers, body)}; every request is recorded in the returned list."""
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        status, headers, body = routes.get(str(req.url), (404, {}, b""))
        return httpx.Response(status, headers=headers, content=body)

    return seen, httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": enrich.USER_AGENT})


def test_pick_follows_a_redirect_to_archive_org(session: Session):
    """Cover Art Archive and Open Library redirect to archive.org storage hosts by design (2026-11-28)."""
    item = _item(session, title="Discovery", media_type="Music")
    start = "https://coverartarchive.org/release-group/x/front"
    seen, client = _redirecting(
        {
            start: (307, {"location": "https://archive.org/download/m/front.jpg"}, b""),
            "https://archive.org/download/m/front.jpg": (302, {"location": "https://ia800.us.archive.org/f.jpg"}, b""),
            "https://ia800.us.archive.org/f.jpg": (200, {"content-type": "image/jpeg"}, IMG),
        }
    )
    enrich.pick_cover(session, item, {"title": "Discovery", "image_url": start}, client)
    assert item.image_url.startswith(enrich.COVER_PREFIX) and len(seen) == 3


def test_pick_refuses_a_redirect_out_of_the_allowlist(session: Session):
    item = _item(session, title="X", media_type="Games")
    start = "https://images.igdb.com/x.jpg"
    for target in (
        "http://10.0.0.5:8080/admin.jpg",
        "https://evil.example/a.jpg",
        "https://archive.org.evil.net/a",
    ):
        seen, client = _redirecting(
            {start: (302, {"location": target}, b""), target: (200, {"content-type": "image/jpeg"}, IMG)}
        )
        with pytest.raises(ValueError):
            enrich.pick_cover(session, item, {"title": "X", "image_url": start}, client)
        assert seen == [start]  # the second hop was never requested


def test_download_stops_reading_at_the_size_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(covers, "MAX_COVER_BYTES", 10)
    read = []

    def body():
        for _ in range(100):
            read.append(1)
            yield b"x" * 8

    def handler(req):
        return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=body())

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(ValueError):
        enrich._download(client, "https://images.igdb.com/x.jpg", "id")
    assert len(read) < 5
