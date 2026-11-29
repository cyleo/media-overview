import os
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database import get_session
from main import app


@pytest.fixture(autouse=True)
def _tmp_uploads(tmp_path, monkeypatch):
    # delete_media sweeps uploads/: with an empty test DB that would wipe a developer's real folder
    import covers

    monkeypatch.setattr(covers, "UPLOAD_DIR", str(tmp_path / "uploads"))


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture(name="client")
def client_fixture(session: Session):
    def get_session_override():
        return session

    app.dependency_overrides[get_session] = get_session_override
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _no_background_enrich(monkeypatch):
    """Tests never hit the real cover APIs or the real engine."""
    import enrich

    monkeypatch.setattr(enrich, "enrich_in_background", lambda item_id: None)
    monkeypatch.setattr(enrich, "enrich_missing_in_background", lambda **kw: None)
