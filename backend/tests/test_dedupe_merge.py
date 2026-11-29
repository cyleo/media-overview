from sqlmodel import Session, select

from dedupe import merge_into_existing
from models import ItemSource, MediaItem


def add(session, **kw):
    item = MediaItem(**kw)
    session.add(item)
    session.commit()
    return item


def test_merge_keeps_sources_that_were_loaded_on_the_duplicate(session: Session):
    keep = add(session, title="F1 25", platform="PS5", media_type="Games")
    dup = add(session, title="F1 25", platform="PS5", media_type="Games", source="paperless")
    session.add(ItemSource(item_id=dup.id, source="paperless", external_ref="paperless:313:0"))
    session.commit()
    assert len(dup.sources) == 1  # loaded, as in a route that showed the item first
    assert merge_into_existing(session, dup).id == keep.id
    session.commit()
    srcs = session.exec(select(ItemSource).where(ItemSource.external_ref == "paperless:313:0")).all()
    assert [s.item_id for s in srcs] == [keep.id]
