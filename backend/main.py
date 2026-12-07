"""API commune ; /health reste indépendant de PostgreSQL et de Kafka."""

import logging
import os
import re

from fastapi import FastAPI

from backend.features.confirmations import router as confirmations_router
from backend.features.coverage import router as coverage_router
from backend.features.nearest import router as nearest_router
from backend.features.routes import router as routes_router

app = FastAPI(
    title="Night Pharmacy Finder",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.include_router(nearest_router)
app.include_router(routes_router)
app.include_router(confirmations_router)
app.include_router(coverage_router)


def _log_targets() -> None:
    """Montre la base et Kafka visés : ils doivent être identiques à ceux du consumer."""
    database = re.sub(r"(://[^:/@]+):[^@]*@", r"\1:***@", os.environ.get("DATABASE_URL", "(non défini)"))
    logging.getLogger("uvicorn.error").info(
        "Database: %s | Kafka: %s", database, os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092"))


_log_targets()


@app.get("/health")
async def health() -> dict[str, str]:
    """Indique seulement que le processus API répond."""
    return {"status": "ok"}
