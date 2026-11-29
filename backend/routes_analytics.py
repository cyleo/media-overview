import statistics
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from database import get_session
from models import AppSettings, MediaItem

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/")
def get_analytics(session: Session = Depends(get_session)) -> Dict[str, Any]:
    items = session.exec(select(MediaItem)).all()
    settings = session.get(AppSettings, 1)
    currency_symbol = settings.currency_symbol if settings and settings.currency_symbol else "€"

    # Digital copies cannot be resold: they count as spent, not as collection value.
    physical = [i for i in items if i.completeness != "digital"]
    digital = [i for i in items if i.completeness == "digital"]
    # `is not None`: an item you valued at 0 is worth 0, not its purchase price.
    total_value = sum((i.current_value if i.current_value is not None else i.purchase_price or 0.0) for i in physical)
    # Spent is the item's own price. An item's sources are documents, not purchases: one purchase often
    # has an order mail, an invoice and a shipping notice with the same amount, so they are not summed.
    total_spent = sum((i.purchase_price or 0.0) for i in items)
    digital_spent = sum((i.purchase_price or 0.0) for i in digital)
    by_account: Dict[str, int] = {}
    for item in digital:
        acc = item.account or "Unknown account"
        by_account[acc] = by_account.get(acc, 0) + 1

    # Real spend per purchase month (YYYY-MM); items without a purchase date are counted apart, not guessed.
    by_month: Dict[str, Dict[str, float]] = {}
    for item in items:
        if item.purchase_date:
            m = by_month.setdefault(item.purchase_date.strftime("%Y-%m"), {"spent": 0.0, "items": 0})
            m["spent"] += item.purchase_price or 0.0
            m["items"] += 1
    spend_by_month = [
        {"month": k, "spent": round(v["spent"], 2), "items": int(v["items"])} for k, v in sorted(by_month.items())
    ]

    by_category: Dict[str, int] = {}
    by_platform: Dict[str, int] = {}

    for item in items:
        cat = item.media_type or "Other"
        by_category[cat] = by_category.get(cat, 0) + 1

        plat = item.platform or "Physical"
        by_platform[plat] = by_platform.get(plat, 0) + 1

    return {
        "total_items": len(items),
        "total_collection_value": round(total_value, 2),
        "total_spent": round(total_spent, 2),
        "physical_spent": round(total_spent - digital_spent, 2),
        "digital_spent": round(digital_spent, 2),
        "physical_items": len(physical),
        "digital_items": len(digital),
        "digital_by_account": by_account,
        "currency_symbol": currency_symbol,
        "by_category": by_category,
        "by_platform": by_platform,
        "spend_by_month": spend_by_month,
        "undated_items": sum(1 for i in items if not i.purchase_date),
        "valued_items": sum(1 for i in physical if i.current_value is not None),
    }


def _cap(rows: List[Dict[str, Any]], keep: int, label: str) -> List[Dict[str, Any]]:
    """Keep the first `keep` rows; sum the rest (and any real `label` row) into one `label` row, last."""
    if len(rows) <= keep:
        return rows
    others = [r for r in rows if r["key"] != label]
    head, rest = others[:keep], others[keep:] + [r for r in rows if r["key"] == label]
    other = {"key": label, "items": 0, "priced": 0, "spent": 0.0}
    for r in rest:
        for f in ("items", "priced", "spent"):
            other[f] += r.get(f, 0)
    return head + [other]


def _groups(entries: List[tuple]) -> List[Dict[str, Any]]:
    """(key, item) pairs -> rows sorted by spent desc, items desc."""
    acc: Dict[str, Dict[str, Any]] = {}
    for key, i in entries:
        g = acc.setdefault(key, {"key": key, "items": 0, "priced": 0, "spent": 0.0})
        g["items"] += 1
        g["priced"] += i.purchase_price is not None
        g["spent"] += i.purchase_price or 0.0
    return sorted(acc.values(), key=lambda g: (-g["spent"], -g["items"], g["key"]))


def _out(rows: List[Dict[str, Any]], drop: tuple = ()) -> List[Dict[str, Any]]:
    return [{k: (round(v, 2) if k == "spent" else v) for k, v in r.items() if k not in drop} for r in rows]


@router.get("/insights")
def get_insights(
    media_type: Optional[str] = None,
    year: Optional[int] = None,
    copy: Optional[Literal["physical", "digital"]] = None,
    platform: Optional[str] = None,
    store: Optional[str] = None,
    session: Session = Depends(get_session),
) -> Dict[str, Any]:
    query = select(MediaItem)
    if media_type:
        query = query.where(MediaItem.media_type == media_type)
    if platform:
        query = query.where(MediaItem.platform == platform)
    if store:
        query = query.where(MediaItem.store == store)
    base = [
        i for i in session.exec(query).all() if copy is None or (i.completeness == "digital") == (copy == "digital")
    ]
    items = [i for i in base if year is None or (i.purchase_date and i.purchase_date.year == year)]
    settings = session.get(AppSettings, 1)

    # Spend is the item's own price, never summed over its sources (documents, not purchases).
    prices = [i.purchase_price for i in items if i.purchase_price]
    # Split by the first dimension that is not already filtered; all three set -> platform.
    filters = {"media_type": media_type, "platform": platform, "store": store}
    split_by = next((d for d, v in filters.items() if not v), "platform")
    fallback = "Other" if split_by == "media_type" else "Unknown"
    groups = _groups([(getattr(i, split_by) or fallback, i) for i in items])
    split = _cap(groups, 6 if len(groups) > 7 else 7, "Other")
    keys = [r["key"] for r in split]

    monthly = year is not None
    if monthly:
        periods = [f"{year}-{m:02d}" for m in range(1, 13)]
    else:
        years = [i.purchase_date.year for i in items if i.purchase_date]
        periods = [str(y) for y in range(min(years), max(years) + 1)] if years else []
    points = {p: {"period": p, "items": 0, "spent": {}} for p in periods}
    for i in items:
        if not i.purchase_date:
            continue
        pt = points[i.purchase_date.strftime("%Y-%m" if monthly else "%Y")]
        k = getattr(i, split_by) or fallback
        k = k if k in keys else "Other"
        pt["items"] += 1
        if i.purchase_price:
            pt["spent"][k] = round(pt["spent"].get(k, 0.0) + i.purchase_price, 2)

    by_copy = _groups([("digital" if i.completeness == "digital" else "physical", i) for i in items])
    top = sorted(
        (i for i in items if i.purchase_price and i.purchase_price > 0), key=lambda i: (-i.purchase_price, i.title)
    )

    return {
        "currency_symbol": settings.currency_symbol if settings and settings.currency_symbol else "€",
        "years": sorted({i.purchase_date.year for i in base if i.purchase_date}),
        "totals": {
            "items": len(items),
            "priced": sum(i.purchase_price is not None for i in items),
            "spent": round(sum(i.purchase_price or 0.0 for i in items), 2),
            "average": round(statistics.mean(prices), 2) if prices else None,
            "median": round(statistics.median(prices), 2) if prices else None,
            "free": sum(i.purchase_price == 0 for i in items),
            "undated": sum(i.purchase_date is None for i in items),
        },
        "split_by": split_by,
        "split": _out(split),
        "timeline": {"granularity": "month" if monthly else "year", "keys": keys, "points": list(points.values())},
        "by_store": _out(_cap(_groups([(i.store or "Unknown", i) for i in items]), 10, "Other stores"), ("priced",)),
        "by_copy": _out(by_copy, ("priced",)),
        "top_items": [
            {
                "id": str(i.id),
                "title": i.title,
                "media_type": i.media_type,
                "platform": i.platform,
                "purchase_price": round(i.purchase_price, 2),
                "purchase_date": i.purchase_date.isoformat() if i.purchase_date else None,
                "image_url": i.image_url,
                "completeness": i.completeness,
            }
            for i in top[:10]
        ],
    }
