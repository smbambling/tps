"""One-off data conversion for D-74 (M59): a software set's one image becomes a container.

Run between the two migrations (`containers` and `container_builds` added, the set's
`image_build` and the instance's `build_tag` not yet dropped):

    alembic upgrade d178736445f8
    python -m tps.maintenance.set_containers          # dry run: lists every change
    python -m tps.maintenance.set_containers --apply  # writes them
    alembic upgrade head

Each set's image becomes one container named after its image (`postgres`), running the
same default build; each instance's own build becomes its build of that container. The old
columns are read from the reflected tables; every change is written through the inventory
write path in one transaction, stamped with the current user (`created_by` /
`updated_by`), then checked as its save would be: any blocking issue rolls the whole run
back and is printed. On success the report snapshot rebuilds. A set that already has
containers is left as it is, so a second run changes nothing.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import Any

from sqlalchemy import MetaData, Table, select
from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_sessionmaker
from tps.domain import service_builds
from tps.domain.changes import evaluate
from tps.schemas.changesets import ChangeRequest
from tps.schemas.inventory import BuildRef, ServiceDraft, SetContainer
from tps.services import inventory, snapshot_hook


def _old_values(session: Session) -> tuple[dict[str, BuildRef], dict[str, str]]:
    """Set ID → its image's default build; instance ID → its own tag. Empty once the old
    columns are dropped."""
    meta = MetaData()
    conn = session.connection()
    profiles = Table("component_profiles", meta, autoload_with=conn)
    instances = Table("service_instances", meta, autoload_with=conn)
    images: dict[str, BuildRef] = {}
    tags: dict[str, str] = {}
    if "image_build" in profiles.c:
        for pid, image in session.execute(
            select(profiles.c.profile_id, profiles.c.image_build).where(
                profiles.c.image_build.is_not(None)
            )
        ):
            images[pid] = BuildRef.model_validate(image)
    if "build_tag" in instances.c:
        for iid, tag in session.execute(
            select(instances.c.instance_id, instances.c.build_tag).where(
                instances.c.build_tag.is_not(None)
            )
        ):
            if tag.strip():
                tags[iid] = tag.strip()
    return images, tags


def plan(session: Session) -> tuple[list[ServiceDraft], list[str]]:
    """The services to write and a line per change."""
    images, tags = _old_values(session)
    repos = {
        p.product_id: p.image_repository
        for p in inventory.list_records(session, "software_product")
    }
    drafts: list[ServiceDraft] = []
    lines: list[str] = []
    for s in inventory.list_records(session, "service"):
        draft = ServiceDraft.model_validate(s.model_dump(exclude={"meta"}))
        named: dict[str, str] = {}  # set ID → its container's name
        profiles = []
        for p in draft.component_profiles:
            image = images.get(p.profile_id)
            if image is None or p.containers:
                profiles.append(p)
                continue
            name = service_builds.container_name_for(repos.get(image.product_id), image.product_id)
            named[p.profile_id] = name
            profiles.append(
                p.model_copy(update={"containers": [SetContainer(name=name, image=image)]})
            )
            lines.append(
                f'{s.service_id}: set "{p.display_name}" runs container {name} '
                f"({image.product_id}:{image.tag})"
            )
        instances = []
        for i in draft.instances:
            tag = tags.get(i.instance_id)
            name = named.get(i.component_profile_id)
            if tag and name and name not in i.container_builds:
                instances.append(
                    i.model_copy(update={"container_builds": {**i.container_builds, name: tag}})
                )
                lines.append(f"{s.service_id}: {i.display_name} runs {name} on its own {tag}")
            else:
                instances.append(i)
        if named:
            drafts.append(
                draft.model_copy(update={"component_profiles": profiles, "instances": instances})
            )
    return drafts, lines


def apply(session: Session, drafts: Sequence[ServiceDraft], user: CurrentUser) -> list[str]:
    """Write every draft in one transaction; the blocking issues found (nothing kept) or []."""
    try:
        for d in drafts:
            row = inventory.load_row(session, "service", d.service_id, for_update=True)
            assert row is not None
            inventory.write_draft(row, d, user)
            inventory.stamp(row, user, created=False)
            session.flush()
        problems = _check(session, drafts)
        if problems:
            session.rollback()
            return problems
        session.commit()
    except BaseException:
        session.rollback()
        raise
    snapshot_hook.rebuild_after_save(session, user)
    return []


def _check(session: Session, drafts: Sequence[ServiceDraft]) -> list[str]:
    out: list[str] = []
    for d in drafts:
        row = inventory.load_row(session, "service", d.service_id)
        assert row is not None
        payload: Any = d.model_dump(mode="json")
        req = ChangeRequest(
            target_type="service",
            target_id=d.service_id,
            base_revision=row.revision,
            payload=payload,
        )
        ctx = inventory.build_context(session, "service", d.service_id, target_exists=True)
        current = inventory.SCHEMA["service"](row)
        for i in evaluate(req, current, ctx).preview.impacts:
            if i.severity == "blocking":
                out.append(f"service {d.service_id}: {i.message}")
    return out


def run(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--apply", action="store_true", help="write the changes listed")
    args = parser.parse_args(argv)
    user = get_current_user()
    with get_sessionmaker()() as session:
        drafts, lines = plan(session)
        session.rollback()  # the reads' transaction; apply opens its own
        print("\n".join(lines) if lines else "Nothing to change.")
        if not drafts:
            return 0
        if not args.apply:
            print("\nDry run: nothing written. Run again with --apply to write these changes.")
            return 0
        problems = apply(session, drafts, user)
        if problems:
            print("\nNothing written: the converted services would be blocked:", file=sys.stderr)
            print("\n".join(f"  {p}" for p in problems), file=sys.stderr)
            return 1
        print(f"\nWritten: {len(drafts)} services (as {user.id}). The report snapshot was rebuilt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
