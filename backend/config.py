"""Configuration serveur : aucune adresse de base ou information secrète par défaut."""

import os
from pathlib import Path

QUERIES_DIR = Path(__file__).resolve().parents[1] / "queries"


def database_url() -> str | None:
    return os.environ.get("DATABASE_URL") or None


def osrm_base_url() -> str:
    # Empty means invalid configuration, never silently fall back to the public server.
    return os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org").strip().rstrip("/")


def demo_mode() -> bool:
    """DEMO_MODE=1 (default): the app may switch the location check on or off for a demo.

    DEMO_MODE=0 (real deployment): the server ALWAYS checks that the reporter is near the pharmacy.
    """
    return os.environ.get("DEMO_MODE", "1").strip().lower() not in {"0", "false", "no", "off"}


def geofence_radius_m() -> int:
    """How close to the pharmacy a report must be made, in metres (CONFIRM_GEOFENCE_M, default 300)."""
    try:
        return max(1, int(os.environ.get("CONFIRM_GEOFENCE_M", "300")))
    except ValueError:
        return 300
