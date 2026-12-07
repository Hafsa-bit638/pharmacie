"""Connexions courtes et en lecture seule pour les endpoints de recherche."""

import psycopg
from psycopg.rows import dict_row

from backend.config import database_url


def connect_readonly():
    url = database_url()
    # url = "postgresql://pharma:pharma@localhost:5432/pharmacy"
    if url is None:
        raise psycopg.OperationalError("DATABASE_URL is not configured")
    return psycopg.connect(
        url,
        connect_timeout=3,
        row_factory=dict_row,
        options="-c default_transaction_read_only=on -c timezone=UTC -c statement_timeout=5000",
    )
