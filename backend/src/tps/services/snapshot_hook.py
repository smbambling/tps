"""Call point for rebuilding the report snapshot after a save.

M3 replaces the body with `reporting.snapshot_builder`; on failure it must keep the
previous snapshot and record a `build_warnings` entry. Callers never roll back a save.
"""

from sqlalchemy.orm import Session


def rebuild_after_save(session: Session) -> None:
    return None
