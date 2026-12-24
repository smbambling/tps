#!/usr/bin/env bash
# Migrate the dev database to head, clear app tables, and load data/dev_seed.sql.
set -euo pipefail
cd "$(dirname "$0")/.."

seed="data/dev_seed.sql"
if [[ ! -f "$seed" ]]; then
  echo "error: $seed not found (run scripts/db_dump.sh first)" >&2
  exit 1
fi

docker compose exec -T backend alembic upgrade head

docker compose exec -T db psql -U tps -d tps -v ON_ERROR_STOP=1 -q <<'SQL'
DO $$
DECLARE tables text;
BEGIN
  SELECT string_agg(format('%I.%I', schemaname, tablename), ', ')
    INTO tables
    FROM pg_tables
   WHERE schemaname = 'public' AND tablename <> 'alembic_version';
  IF tables IS NOT NULL THEN
    EXECUTE 'TRUNCATE ' || tables || ' RESTART IDENTITY CASCADE';
  END IF;
END $$;
SQL

docker compose exec -T db psql -U tps -d tps -v ON_ERROR_STOP=1 -q < "$seed"
echo "Restored $seed"
