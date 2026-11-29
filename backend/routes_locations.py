import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from database import get_session
from models import Location, LocationCreate, MediaItem

router = APIRouter(prefix="/api/locations", tags=["locations"])


@router.get("/", response_model=List[Location])
def list_locations(session: Session = Depends(get_session)):
    # No seeding: defaults came back every time the owner deleted the last location.
    return session.exec(select(Location)).all()


@router.post("/", response_model=Location)
def create_location(body: LocationCreate, session: Session = Depends(get_session)):
    if not body.name.strip():
        raise HTTPException(status_code=400, detail="Name is required")
    location = Location(name=body.name.strip())  # the id is ours: a client-chosen duplicate id was a 500
    session.add(location)
    session.commit()
    session.refresh(location)
    return location


@router.delete("/{location_id}")
def delete_location(location_id: uuid.UUID, session: Session = Depends(get_session)):
    loc = session.get(Location, location_id)
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found")
    for item in session.exec(select(MediaItem).where(MediaItem.location_id == location_id)).all():
        item.location_id = None
        session.add(item)
    session.delete(loc)
    session.commit()
    return {"status": "ok", "message": "Location deleted"}
