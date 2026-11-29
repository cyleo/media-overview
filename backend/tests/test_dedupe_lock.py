from sqlmodel import Session

import dedupe


def test_find_or_merge_matches_and_writes_under_the_write_lock(session: Session, monkeypatch):
    # Concurrent webhook calls must not both miss each other (review 2026-11-25): matching runs under the lock.
    seen = []
    real = dedupe._find_matching_item

    def spy(*args, **kwargs):
        seen.append(dedupe.WRITE_LOCK._is_owned())
        return real(*args, **kwargs)

    monkeypatch.setattr(dedupe, "_find_matching_item", spy)
    dedupe.find_or_merge(session, title="F1 25", platform="PS5", media_type="Games", source="paperless")
    assert seen and all(seen)
    assert not dedupe.WRITE_LOCK._is_owned()
