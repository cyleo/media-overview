import os
import sqlite3

from alembic.config import Config

from alembic import command

INDEXES = {
    "ix_location_name",
    "ix_mediaitem_title",
    "ix_mediaitem_platform",
    "ix_mediaitem_media_type",
    "ix_mediaitem_barcode",
}


def _indexes(db) -> set:
    con = sqlite3.connect(db)
    try:
        return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    finally:
        con.close()


def test_missing_indexes_migration_is_idempotent(tmp_path, monkeypatch):
    import main

    db = tmp_path / "idx.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db}")
    main.init_db()
    assert INDEXES <= _indexes(db)

    cfg = Config(os.path.join(os.path.dirname(main.__file__), "alembic.ini"))
    command.downgrade(cfg, "h6c7d8e9f0a1")
    assert not INDEXES & _indexes(db)

    command.upgrade(cfg, "head")
    command.stamp(cfg, "h6c7d8e9f0a1")  # indexes exist, version says they do not: upgrade must not fail
    command.upgrade(cfg, "head")
    assert INDEXES <= _indexes(db)
