"""One-off data conversion for D-43: one environment per instance.

Run between the two migrations (`service_instances.environment` added, `environments`
not yet dropped):

    alembic upgrade 80d89d5b82f0
    python -m tps.maintenance.environments_to_one
    alembic upgrade head

Each instance keeps the first of its environments (trimmed); instances that had more
are listed so they can be checked. Tables are reflected, so this does not depend on the
ORM models.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence

from sqlalchemy import MetaData, Table, select, update

from tps.db.session import get_engine


def first_environment(values: Sequence[str] | None) -> tuple[str | None, list[str]]:
    """(kept value, dropped values). Pure."""
    cleaned = [" ".join(v.split()) for v in values or () if v and v.strip()]
    return (cleaned[0] if cleaned else None), cleaned[1:]


def run() -> int:
    meta = MetaData()
    with get_engine().begin() as conn:
        t = Table("service_instances", meta, autoload_with=conn)
        if "environments" not in t.c or "environment" not in t.c:
            print("Nothing to do: run between the two D-43 migrations.", file=sys.stderr)
            return 1
        rows = conn.execute(select(t.c.instance_id, t.c.environments)).all()
        for iid, values in rows:
            kept, dropped = first_environment(values)
            conn.execute(update(t).where(t.c.instance_id == iid).values(environment=kept))
            if dropped:
                print(f"{iid}: kept {kept!r}, dropped {', '.join(map(repr, dropped))}")
        print(f"Converted {len(rows)} instances.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
