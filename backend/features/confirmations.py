"""Slice B endpoints for pharmacy confirmations and report freshness."""

import logging
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool
import psycopg

from backend.config import demo_mode, geofence_radius_m
from backend.db import connect_readonly
from backend.features.confirmation_producer import PublishError, build_message, publish_confirmation
from confirm.freshness import OPEN_NOW_QUERY, RECENT_QUERY

router = APIRouter(tags=["confirmations"])
logger = logging.getLogger(__name__)

# Distance between the reporter and the pharmacy, measured by PostGIS on the geography type.
# Coordinates are only used for this one computation: never logged, stored or sent to Kafka.
DISTANCE_QUERY = """
SELECT ST_Distance(geom, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography) AS distance_m
FROM pharmacies
WHERE id = %(id)s
"""


class ConfirmationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pharmacy_id: int = Field(strict=True, ge=1)
    status: Literal["open", "closed"]
    # Anonymous per-installation id, so the database can count DIFFERENT reporters (quorum).
    reporter_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{8,64}$")
    # Location check. In DEMO_MODE=1 the app decides (demo switch); with DEMO_MODE=0 it is always on.
    verify_location: StrictBool = False
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)


def _distance_value(row) -> float:
    return float(row["distance_m"] if hasattr(row, "keys") else row[0])


@router.post("/confirmations", status_code=202)
def send_confirmation(body: ConfirmationIn):
    """Queue a report in Kafka; 202 does not mean the consumer has stored it yet."""
    check_location = body.verify_location or not demo_mode()
    if check_location and (body.latitude is None or body.longitude is None):
        raise HTTPException(status_code=422, detail={
            "code": "location_required",
            "message": "Votre position est nécessaire pour vérifier le signalement.",
        })

    try:
        with connect_readonly() as conn:
            if check_location:
                row = conn.execute(DISTANCE_QUERY, {
                    "lon": body.longitude, "lat": body.latitude, "id": body.pharmacy_id,
                }).fetchone()
            else:
                row = conn.execute(
                    "SELECT 1 FROM pharmacies WHERE id = %s",
                    (body.pharmacy_id,),
                ).fetchone()
    except psycopg.Error as exc:
        logger.warning("Confirmation lookup unavailable (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Service de confirmation indisponible.") from None
    if not row:
        raise HTTPException(status_code=404, detail="Pharmacie inconnue.")

    distance_m = None
    if check_location:
        distance_m = int(round(_distance_value(row)))
        radius_m = geofence_radius_m()
        if distance_m > radius_m:
            raise HTTPException(status_code=403, detail={
                "code": "too_far",
                "distance_m": distance_m,
                "radius_m": radius_m,
                "message": "Vous êtes trop loin de la pharmacie pour signaler son état.",
            })

    message = build_message(body.pharmacy_id, body.status, body.reporter_id)
    try:
        publish_confirmation(message)
    except PublishError:
        raise HTTPException(status_code=503, detail="Impossible d’envoyer le signalement.") from None

    response = {"event_id": message["event_id"], "status": message["status"]}
    if check_location:
        response.update({"verified": True, "distance_m": distance_m})
    return response


@router.get("/open-now")
def open_now():
    """Open pharmacies and database-calculated confirmation ages."""
    try:
        with connect_readonly() as conn:
            return conn.execute(OPEN_NOW_QUERY).fetchall()
    except psycopg.Error as exc:
        logger.warning("Open-now query unavailable (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Service de recherche indisponible.") from None


@router.get("/confirmations/recent")
def recent_confirmations(limit: int = Query(10, ge=1, le=50)):
    """Recent reports, including closed pharmacies excluded from /open-now."""
    try:
        with connect_readonly() as conn:
            return conn.execute(RECENT_QUERY, {"limit": limit}).fetchall()
    except psycopg.Error as exc:
        logger.warning("Recent confirmations query unavailable (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Service de recherche indisponible.") from None
