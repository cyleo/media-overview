from sqlmodel import Session

from dedupe import find_or_merge, titles_match


def test_a_key_shop_copy_joins_the_one_steam_copy(session: Session):
    steam, _, _ = find_or_merge(
        session,
        title="Planet Zoo",
        platform="PC",
        media_type="Games",
        source="paperless",
        completeness="digital",
        account="Steam",
        store="Steam",
    )
    key, merged, _ = find_or_merge(
        session, title="Planet Zoo", platform="PC", media_type="Games", source="paperless", store="Eneba"
    )
    assert merged and key.id == steam.id


def test_a_key_does_not_guess_between_two_store_accounts(session: Session):
    a, _, _ = find_or_merge(
        session,
        title="Anno 1800",
        platform="PC",
        media_type="Games",
        source="paperless",
        completeness="digital",
        account="Steam",
    )
    b, _, _ = find_or_merge(
        session,
        title="Anno 1800",
        platform="PC",
        media_type="Games",
        source="paperless",
        completeness="digital",
        account="Ubisoft",
    )
    key, merged, _ = find_or_merge(
        session, title="Anno 1800", platform="PC", media_type="Games", source="paperless", store="Instant Gaming"
    )
    assert not merged and key.id not in (a.id, b.id)


def test_console_digital_and_physical_copies_stay_apart(session: Session):
    disc, _, _ = find_or_merge(session, title="Astro Bot", platform="PS5", media_type="Games", source="paperless")
    dig, merged, _ = find_or_merge(
        session,
        title="Astro Bot",
        platform="PS5",
        media_type="Games",
        source="paperless",
        completeness="digital",
        account="PlayStation Store",
    )
    assert not merged and dig.id != disc.id


def test_a_title_cut_off_with_an_ellipsis_matches_the_title_it_starts():
    assert titles_match("World of Warcraft: M...", "World of Warcraft: Midnight")
    assert titles_match("Noctua NF-A12x25 5V PWM…", "Noctua NF-A12x25 5V PWM Premium Fan")
    assert not titles_match("World of Warcraft: M...", "World of Warcraft: The War Within")
    assert not titles_match("FIFA...", "FIFA 23")
