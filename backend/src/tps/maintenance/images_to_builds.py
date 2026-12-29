"""One-off data conversion for D-73 (M57): image platforms and copied contents → builds.

    python -m tps.maintenance.images_to_builds          # dry run: lists every change
    python -m tps.maintenance.images_to_builds --apply  # writes them

The plan is `domain/image_migration.py`. A dry run writes nothing. `--apply` writes every
change in one transaction, stamped with the current user (`created_by` / `updated_by`),
then checks each written record as its save would (preview rules); any blocking issue
rolls the whole run back and is printed. On success the report snapshot rebuilds. Records
listed to settle are left as they are: settle them by hand and run again (a second run
plans only what is left).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import Any

from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_sessionmaker
from tps.domain import image_migration
from tps.domain.changes import evaluate
from tps.schemas.changesets import ChangeRequest, TargetType
from tps.schemas.inventory import PlatformDraft, ServiceDraft, SoftwareProductDraft
from tps.services import evidence, inventory, snapshot_hook


def build_plan(session: Session) -> image_migration.Plan:
    def drafts[D: (SoftwareProductDraft, PlatformDraft, ServiceDraft)](
        target: TargetType, model: type[D]
    ) -> list[D]:
        return [
            model.model_validate(r.model_dump(exclude={"meta"}))
            for r in inventory.list_records(session, target)
        ]

    return image_migration.plan(
        products=drafts("software_product", SoftwareProductDraft),
        platforms=drafts("platform", PlatformDraft),
        services=drafts("service", ServiceDraft),
        team_names={t.team_id: t.display_name for t in inventory.list_records(session, "team")},
        charts=evidence.load_index(session).charts,
    )


def _writes(plan: image_migration.Plan) -> list[tuple[TargetType, str, Any]]:
    return [
        *(("software_product", p.product_id, p) for p in plan.products),
        *(("platform", p.platform_id, p) for p in plan.platforms),
        *(("service", s.service_id, s) for s in plan.services),
    ]


def apply(session: Session, plan: image_migration.Plan, user: CurrentUser) -> list[str]:
    """Write the plan in one transaction; the blocking issues found (nothing kept) or []."""
    writes = _writes(plan)
    try:
        for target, target_id, draft in writes:
            row = inventory.load_row(session, target, target_id, for_update=True)
            created = row is None
            if row is None:
                row = inventory.ROW_TYPES[target]()
                session.add(row)
            inventory.write_draft(row, draft, user)
            inventory.stamp(row, user, created=created)
            session.flush()
        for platform_id in plan.remove_platforms:
            row = inventory.load_row(session, "platform", platform_id, for_update=True)
            if row is not None:
                session.delete(row)
        session.flush()
        problems = _check(session, writes)
        if problems:
            session.rollback()
            return problems
        session.commit()
    except BaseException:
        session.rollback()
        raise
    snapshot_hook.rebuild_after_save(session, user)
    return []


def _check(session: Session, writes: Sequence[tuple[TargetType, str, Any]]) -> list[str]:
    """Each written record as its own save would see it, with every other change in place."""
    out: list[str] = []
    for target, target_id, draft in writes:
        row = inventory.load_row(session, target, target_id)
        assert row is not None
        req = ChangeRequest(
            target_type=target,
            target_id=target_id,
            base_revision=row.revision,
            payload=draft.model_dump(mode="json"),
        )
        ctx = inventory.build_context(session, target, target_id, target_exists=True)
        current = inventory.SCHEMA[target](row)
        for i in evaluate(req, current, ctx).preview.impacts:
            if i.severity == "blocking":
                out.append(f"{target} {target_id}: {i.message}")
    return out


def run(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--apply", action="store_true", help="write the changes listed")
    args = parser.parse_args(argv)
    user = get_current_user()
    with get_sessionmaker()() as session:
        plan = build_plan(session)
        session.rollback()  # the reads' transaction; apply opens its own
        print("\n".join(plan.report()))
        if not args.apply:
            if plan.changes:
                print("\nDry run: nothing written. Run again with --apply to write these changes.")
            return 0
        if not plan.changes:
            return 0
        problems = apply(session, plan, user)
        if problems:
            print("\nNothing written: the migrated records would be blocked:", file=sys.stderr)
            print("\n".join(f"  {p}" for p in problems), file=sys.stderr)
            return 1
        print(
            f"\nWritten: {len(plan.products)} image products, {len(plan.platforms)} Local host "
            f"platforms, {len(plan.services)} services; {len(plan.remove_platforms)} image "
            f"platforms removed (as {user.id}). The report snapshot was rebuilt."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
