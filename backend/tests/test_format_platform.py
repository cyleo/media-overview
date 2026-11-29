"""A film or album sent without a platform takes its format from the edition (2026-11-28)."""

import pytest
from sqlmodel import Session

from dedupe import find_or_merge, format_platform


@pytest.mark.parametrize(
    "edition,title,expected",
    [
        ("4K UHD Blu-ray", "Jurassic World: Fallen Kingdom", "4K UHD Blu-ray"),
        ("4K Ultra HD", "Kingsman", "4K UHD Blu-ray"),
        ("3D Blu-ray", "Animals United", "Blu-ray 3D"),
        ("Blu-ray", "Finding Nemo 3D", "Blu-ray 3D"),
        ("Blu-ray", "Warcraft: The Beginning", "Blu-ray"),
        ("DVD", "Gendarme", "DVD"),
        ("2-DVD", "Gendarme", "DVD"),
        ("DVD Box", "Gendarme", "DVD"),
        ("4K Remastered", "Alien", None),
        ("4K Restoration Blu-ray", "Alien", "Blu-ray"),
        ("4K Blu-ray", "Alien", "4K UHD Blu-ray"),
        ("UHD", "Alien", "4K UHD Blu-ray"),
        ("Includes DVD and Digital Copy", "Skyfall", None),
        ("Limited Edition Collectable Tin", "Band Of Brothers", None),
        (None, "Gerechtigheid", None),
    ],
)
def test_film_platform_from_edition(edition, title, expected):
    assert format_platform("Movies", edition, title) == expected


def test_digital_film_is_not_physical():
    assert format_platform("Movies", None, "The LEGO Batman Movie", "digital") == "Digital"


def test_invoice_film_gets_its_disc_and_still_joins_the_snapped_disc(session: Session):
    item, merged, _ = find_or_merge(session, title="Warcraft", media_type="film", edition="Blu-ray", source="paperless")
    assert not merged and item.platform == "Blu-ray"
    same, merged, _ = find_or_merge(session, title="Warcraft", platform="Blu-ray", media_type="Movies", source="snap")
    assert merged and same.id == item.id


def test_a_given_platform_and_games_are_left_alone(session: Session):
    film, _, _ = find_or_merge(session, title="Dune", platform="DVD", media_type="Movies", edition="4K UHD Blu-ray")
    game, _, _ = find_or_merge(session, title="Halo", media_type="Games", edition="Blu-ray")
    assert film.platform == "DVD" and game.platform is None


@pytest.mark.parametrize(
    "edition,expected",
    [("CD", "CD"), ("Audio CD", "CD"), ("2CD", "CD"), ("Vinyl LP", "Vinyl"), ("2LP", "Vinyl"), ("Remastered", None)],
)
def test_album_format_from_edition(edition, expected):
    assert format_platform("Music", edition) == expected


def test_album_from_an_invoice_gets_its_format(session: Session):
    item, _, _ = find_or_merge(session, title="Discovery", media_type="muziek", edition="Vinyl LP", creator="Daft Punk")
    assert item.platform == "Vinyl"
