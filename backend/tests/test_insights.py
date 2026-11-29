import uuid
from datetime import datetime

from fastapi.testclient import TestClient
from sqlmodel import Session

from models import AppSettings, ItemSource, MediaItem


def add(session: Session, title: str, price=None, date=None, **kw) -> MediaItem:
    item = MediaItem(
        title=title,
        purchase_price=price,
        purchase_date=datetime.fromisoformat(date) if date else None,
        **kw,
    )
    session.add(item)
    session.commit()
    return item


def seed(session: Session):
    add(session, "Zelda", 60, "2020-03-10", media_type="Games", platform="Switch", store="Bol", completeness="complete")
    add(session, "Hades", 20, "2020-05-01", media_type="Games", platform="PS5", store="Steam", completeness="digital")
    add(
        session, "Free Game", 0, "2021-01-01", media_type="Games", platform="PS5", store="Steam", completeness="digital"
    )
    add(session, "Alien", 10, "2022-07-01", media_type="Movies", platform="Blu-ray", completeness="complete")
    add(session, "Mystery", None, None, media_type="Movies")


def test_totals_ignore_free_and_unpriced_for_average_and_median(client: TestClient, session: Session):
    seed(session)
    r = client.get("/api/analytics/insights").json()
    assert r["currency_symbol"] == "€"
    assert r["totals"] == {
        "items": 5,
        "priced": 4,
        "spent": 90.0,
        "average": 30.0,  # (60 + 20 + 10) / 3: the free and the unpriced item do not count
        "median": 20.0,
        "free": 1,
        "undated": 1,
    }
    assert r["years"] == [2020, 2021, 2022]
    assert r["split_by"] == "media_type"
    assert [(s["key"], s["items"], s["priced"], s["spent"]) for s in r["split"]] == [
        ("Games", 3, 3, 80.0),
        ("Movies", 2, 1, 10.0),
    ]
    assert r["timeline"]["granularity"] == "year"
    assert [p["period"] for p in r["timeline"]["points"]] == ["2020", "2021", "2022"]
    p2020 = r["timeline"]["points"][0]
    assert p2020 == {"period": "2020", "items": 2, "spent": {"Games": 80.0}}
    assert r["timeline"]["points"][1]["spent"] == {}
    assert r["by_copy"] == [
        {"key": "physical", "items": 3, "spent": 70.0},
        {"key": "digital", "items": 2, "spent": 20.0},
    ]
    assert [t["title"] for t in r["top_items"]] == ["Zelda", "Hades", "Alien"]
    assert r["top_items"][0]["purchase_price"] == 60.0


def test_media_type_filter_splits_by_platform(client: TestClient, session: Session):
    seed(session)
    r = client.get("/api/analytics/insights", params={"media_type": "Games"}).json()
    assert r["split_by"] == "platform"
    assert [(s["key"], s["spent"]) for s in r["split"]] == [("Switch", 60.0), ("PS5", 20.0)]
    assert r["totals"]["items"] == 3
    assert r["timeline"]["keys"] == ["Switch", "PS5"]
    assert r["years"] == [2020, 2021]


def test_year_filter_gives_twelve_months_but_keeps_years_list(client: TestClient, session: Session):
    seed(session)
    r = client.get("/api/analytics/insights", params={"year": 2020}).json()
    assert r["years"] == [2020, 2021, 2022]
    assert r["totals"]["items"] == 2
    assert r["totals"]["spent"] == 80.0
    assert r["totals"]["undated"] == 0
    tl = r["timeline"]
    assert tl["granularity"] == "month"
    assert [p["period"] for p in tl["points"]] == [f"2020-{m:02d}" for m in range(1, 13)]
    assert tl["points"][2] == {"period": "2020-03", "items": 1, "spent": {"Games": 60.0}}
    assert tl["points"][4]["spent"] == {"Games": 20.0}
    assert tl["points"][0] == {"period": "2020-01", "items": 0, "spent": {}}


def test_copy_filter(client: TestClient, session: Session):
    seed(session)
    d = client.get("/api/analytics/insights", params={"copy": "digital"}).json()
    assert d["totals"]["items"] == 2 and d["totals"]["spent"] == 20.0
    assert d["by_copy"] == [{"key": "digital", "items": 2, "spent": 20.0}]
    assert d["years"] == [2020, 2021]
    p = client.get("/api/analytics/insights", params={"copy": "physical"}).json()
    assert p["totals"]["items"] == 3 and p["totals"]["spent"] == 70.0
    assert [c["key"] for c in p["by_copy"]] == ["physical"]
    assert p["years"] == [2020, 2022]


def test_copy_rejects_other_values(client: TestClient):
    assert client.get("/api/analytics/insights", params={"copy": "foo"}).status_code == 422


def test_platforms_are_capped_to_seven_with_other_last(client: TestClient, session: Session):
    for n in range(9):  # P0 costs 10, P1 20, ... P8 90
        add(session, f"G{n}", 10 * (n + 1), "2020-01-01", media_type="Games", platform=f"P{n}")
    r = client.get("/api/analytics/insights", params={"media_type": "Games"}).json()
    keys = [s["key"] for s in r["split"]]
    assert keys == ["P8", "P7", "P6", "P5", "P4", "P3", "Other"]
    assert r["split"][-1] == {"key": "Other", "items": 3, "priced": 3, "spent": 60.0}  # P2 + P1 + P0
    assert r["timeline"]["keys"] == keys
    assert r["timeline"]["points"][0]["spent"]["Other"] == 60.0
    assert sum(r["timeline"]["points"][0]["spent"].values()) == 450.0


def test_real_other_key_merges_into_the_cap(client: TestClient, session: Session):
    for n in range(8):
        add(session, f"G{n}", 10 * (n + 2), media_type=f"T{n}")
    add(session, "Untyped", 1000)  # media_type None -> "Other", ranks first
    r = client.get("/api/analytics/insights").json()
    keys = [s["key"] for s in r["split"]]
    assert len(keys) == 7 and keys.count("Other") == 1 and keys[-1] == "Other"
    assert r["split"][-1]["spent"] == 1000 + 20 + 30  # Untyped + T0 + T1


def test_stores_top_ten_and_other_stores(client: TestClient, session: Session):
    for n in range(12):
        add(session, f"S{n}", 10 + n, store=f"Shop{n}")
    add(session, "NoStore", 1)
    r = client.get("/api/analytics/insights").json()
    stores = r["by_store"]
    assert len(stores) == 11
    assert stores[0] == {"key": "Shop11", "items": 1, "spent": 21.0}
    assert stores[-1] == {"key": "Other stores", "items": 3, "spent": 10 + 11 + 1.0}  # Shop0, Shop1, Unknown
    assert "Unknown" not in [s["key"] for s in stores]


def test_item_sources_do_not_change_spent(client: TestClient, session: Session):
    item = add(session, "Hades", 60, "2020-01-01", media_type="Games")
    for ref in ("a", "b"):
        session.add(ItemSource(item_id=item.id, source="paperless", external_ref=ref, price=60))
    session.commit()
    r = client.get("/api/analytics/insights").json()
    assert r["totals"]["spent"] == 60.0
    assert r["split"][0]["spent"] == 60.0


def test_currency_symbol_from_settings(client: TestClient, session: Session):
    session.add(AppSettings(id=1, currency_symbol="$"))
    session.commit()
    assert client.get("/api/analytics/insights").json()["currency_symbol"] == "$"


def test_empty_database(client: TestClient):
    r = client.get("/api/analytics/insights").json()
    assert r["years"] == []
    assert r["totals"] == {
        "items": 0,
        "priced": 0,
        "spent": 0.0,
        "average": None,
        "median": None,
        "free": 0,
        "undated": 0,
    }
    assert r["split"] == [] and r["by_store"] == [] and r["by_copy"] == [] and r["top_items"] == []
    assert r["timeline"] == {"granularity": "year", "keys": [], "points": []}
    assert client.get("/api/analytics/insights", params={"year": 2020}).json()["timeline"]["points"][0]["items"] == 0


def test_top_items_ties_by_title_and_cap(client: TestClient, session: Session):
    for n in range(12):
        add(session, f"T{n:02d}", 50, "2020-01-01", media_type="Games", image_url="u")
    top = client.get("/api/analytics/insights").json()["top_items"]
    assert [t["title"] for t in top] == [f"T{n:02d}" for n in range(10)]
    assert set(top[0]) == {
        "id",
        "title",
        "media_type",
        "platform",
        "purchase_price",
        "purchase_date",
        "image_url",
        "completeness",
    }
    uuid.UUID(top[0]["id"])


def test_platform_filter_splits_by_store(client: TestClient, session: Session):
    seed(session)
    r = client.get("/api/analytics/insights", params={"media_type": "Games", "platform": "PS5"}).json()
    assert r["split_by"] == "store"
    assert r["totals"]["items"] == 2 and r["totals"]["spent"] == 20.0
    assert [(s["key"], s["items"], s["spent"]) for s in r["split"]] == [("Steam", 2, 20.0)]
    assert r["timeline"]["keys"] == ["Steam"]
    assert r["years"] == [2020, 2021]


def test_store_filter_without_media_type_splits_by_media_type(client: TestClient, session: Session):
    seed(session)
    r = client.get("/api/analytics/insights", params={"store": "Bol"}).json()
    assert r["split_by"] == "media_type"
    assert r["totals"]["items"] == 1 and r["totals"]["spent"] == 60.0
    assert [(s["key"], s["spent"]) for s in r["split"]] == [("Games", 60.0)]
    assert r["by_store"] == [{"key": "Bol", "items": 1, "spent": 60.0}]
    assert [t["title"] for t in r["top_items"]] == ["Zelda"]


def test_all_three_filters_split_by_platform(client: TestClient, session: Session):
    seed(session)
    params = {"media_type": "Games", "platform": "PS5", "store": "Steam"}
    r = client.get("/api/analytics/insights", params=params).json()
    assert r["split_by"] == "platform"
    assert [(s["key"], s["items"], s["spent"]) for s in r["split"]] == [("PS5", 2, 20.0)]
    assert r["totals"]["items"] == 2


def test_years_honours_platform_and_store_but_not_year(client: TestClient, session: Session):
    seed(session)
    r = client.get("/api/analytics/insights", params={"platform": "PS5", "year": 2021}).json()
    assert r["years"] == [2020, 2021]
    assert r["totals"]["items"] == 1 and r["totals"]["spent"] == 0.0
    r = client.get("/api/analytics/insights", params={"store": "Bol", "year": 2022}).json()
    assert r["years"] == [2020]
    assert r["totals"]["items"] == 0


def test_store_split_falls_back_to_unknown(client: TestClient, session: Session):
    add(session, "A", 30, "2020-01-01", media_type="Games", platform="PC", store="Steam")
    add(session, "B", 10, "2020-02-01", media_type="Games", platform="PC")
    r = client.get("/api/analytics/insights", params={"media_type": "Games", "platform": "PC"}).json()
    assert r["split_by"] == "store"
    assert [(s["key"], s["spent"]) for s in r["split"]] == [("Steam", 30.0), ("Unknown", 10.0)]
    assert r["timeline"]["keys"] == ["Steam", "Unknown"]
    assert r["timeline"]["points"][0]["spent"] == {"Steam": 30.0, "Unknown": 10.0}
