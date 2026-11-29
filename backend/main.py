import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, SQLModel

import covers
from auth import PasswordMiddleware
from database import engine
from models import *  # noqa: F403, F401
from routes_analytics import router as analytics_router
from routes_locations import router as locations_router
from routes_mcp import router as mcp_router
from routes_media import router as media_router
from routes_settings import router as settings_router
from routes_sync import router as sync_router

logger = logging.getLogger("media_tracker")


def init_db():
    """Bring the schema up to date. A failed migration stops the start: carrying on used to hide it, and the
    create_all fallback then left a database that no later migration could upgrade."""
    from alembic.config import Config

    from alembic import command

    alembic_ini_path = os.path.join(os.path.dirname(__file__), "alembic.ini")
    if not os.path.exists(alembic_ini_path):  # no migrations shipped (tests, a bare checkout)
        SQLModel.metadata.create_all(engine)
        return
    command.upgrade(Config(alembic_ini_path), "head")  # alembic/env.py reads DATABASE_URL
    logger.info("Alembic migrations executed successfully.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    try:
        with Session(engine) as session:
            covers.sweep_uploads(session)
    except Exception:
        logger.exception("upload sweep failed")
    yield


app = FastAPI(title="Media Overview API", lifespan=lifespan)

app.add_middleware(PasswordMiddleware)

# The frontend reaches the API through its own /api rewrite (same origin), so CORS is off
# unless you serve the frontend from another origin: CORS_ORIGINS=https://a.example,https://b.example
cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

app.include_router(media_router)
app.include_router(settings_router)
app.include_router(locations_router)
app.include_router(analytics_router)
app.include_router(sync_router)
app.include_router(mcp_router)


@app.get("/")
def read_root():
    return {"status": "ok", "message": "Media Overview API is running."}
