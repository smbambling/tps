"""Call point for rebuilding the report snapshot after a save.

`snapshot_builder.rebuild` keeps the previous snapshot and records a `build_warnings`
entry on failure. Callers never roll back a save.
"""

from sqlalchemy.orm import Session

from tps.auth import CurrentUser


def rebuild_after_save(session: Session, user: CurrentUser) -> None:
    from tps.reporting import snapshot_builder  # local: the builder imports services

    snapshot_builder.rebuild(session, user)
