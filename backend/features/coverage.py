"""Slice B endpoint for spatial coverage."""

import logging

from fastapi import APIRouter, HTTPException, Query
import psycopg

from backend.db import connect_readonly
from zones.coverage_map import compute_coverage
from zones.districts import compute_districts
from zones.reinforce import MAX_COUNT, compute_reinforcements

router = APIRouter(tags=["coverage"])
logger = logging.getLogger(__name__)


@router.get("/coverage")
def coverage(radius_km: float = Query(3.0, ge=0.5, le=10, allow_inf_nan=False)):
    """Return green/amber GeoJSON zones and coverage percentages."""
    try:
        with connect_readonly() as conn:
            return compute_coverage(conn, radius_km * 1000)
    except psycopg.Error as exc:
        logger.warning("Coverage query unavailable (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Service de couverture indisponible.") from None


@router.get("/coverage/districts")
def coverage_by_district(radius_km: float = Query(3.0, ge=0.5, le=10, allow_inf_nan=False)):
    """Coverage of each arrondissement, least covered first (zones are approximate by default)."""
    try:
        with connect_readonly() as conn:
            return compute_districts(conn, radius_km * 1000)
    except psycopg.errors.UndefinedTable:
        # Database created before sql/09_districts.sql: no arrondissements to show.
        return {"radius_m": radius_km * 1000, "approximate": True, "districts": []}
    except psycopg.Error as exc:
        logger.warning("District coverage unavailable (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Service de couverture indisponible.") from None


@router.get("/coverage/reinforcements")
def coverage_reinforcements(
    radius_km: float = Query(3.0, ge=0.5, le=10, allow_inf_nan=False),
    count: int = Query(3, ge=1, le=MAX_COUNT),
):
    """The off-duty pharmacies that would cover the most uncovered area if put on duty."""
    try:
        with connect_readonly() as conn:
            return compute_reinforcements(conn, radius_km * 1000, count)
    except psycopg.Error as exc:
        logger.warning("Reinforcement query unavailable (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Service de couverture indisponible.") from None
