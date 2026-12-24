#!/usr/bin/env bash
# Dump dev data (data only, plain SQL) to data/dev_seed.sql.
set -euo pipefail
cd "$(dirname "$0")/.."

out="data/dev_seed.sql"
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT

docker compose exec -T db pg_dump -U tps -d tps \
  --data-only --no-owner --no-privileges --column-inserts \
  --exclude-table=alembic_version > "$tmp"
mv "$tmp" "$out"
echo "Wrote $out"
