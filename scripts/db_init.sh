#!/bin/sh
# Database initialisation for `docker compose up` (service "db-init"). Never destroys data.
#   - empty database  -> creates the schema and the demo data (every sql/*.sql, in order)
#   - existing data   -> keeps it, applies only the idempotent migrations (08 quorum, 09 districts)
# To start again from scratch:  docker compose down -v   (the -v also deletes the database volume)
set -eu

export PGPASSWORD="${PGPASSWORD:-pharma}"
# DB_HOST / DB_NAME / SQL_DIR only exist so the script can be tested outside Docker.
SQL_DIR="${SQL_DIR:-/sql}"
PSQL="psql -h ${DB_HOST:-db} -U pharma -d ${DB_NAME:-pharmacy} -v ON_ERROR_STOP=1 -q"

exists=$($PSQL -tA -c "SELECT to_regclass('public.pharmacies') IS NOT NULL")

if [ "$exists" = "f" ]; then
  echo "Empty database: creating the schema and the demo data."
  for f in "$SQL_DIR"/*.sql; do
    echo "  running $f"
    $PSQL -f "$f" > /dev/null
  done
else
  echo "Existing database: your data is kept; applying the idempotent migrations only."
  for f in "$SQL_DIR/08_closed_quorum.sql" "$SQL_DIR/09_districts.sql"; do
    echo "  running $f"
    $PSQL -f "$f" > /dev/null
  done
fi
echo "Database ready."
