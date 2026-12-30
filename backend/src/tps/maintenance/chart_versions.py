"""One-off data conversion for D-76 (M61): a chart's components become its catalog versions.

    python -m tps.maintenance.chart_versions          # dry run: lists every change
    python -m tps.maintenance.chart_versions --apply  # writes them

For each Helm chart product: its versions are built from the services' chart components,
the first service's builds (by service ID, then set and chart order) per chart and version
becoming the version's images, named after each image (`prometheus`), and the other
services' differences becoming their own builds (`image_builds`). A chart with a release
source is External, one without Custom. The installations owned by charts are removed.

Plain software owned by a chart (D-75), or a component whose build the catalog doesn't
hold, stops the run before anything is written: it is listed, to be turned into a build by
hand first. Every change is written through the inventory write path in one transaction,
stamped with the current user (`created_by` / `updated_by`), then checked as its save would
be: any blocking issue rolls the whole run back and is printed. On success the report
snapshot rebuilds. A second run changes nothing.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from tps.auth import CurrentUser, get_current_user
from tps.db.session import get_sessionmaker
from tps.domain import builds, service_builds
from tps.domain.changes import evaluate
from tps.schemas.changesets import ChangeRequest, TargetType
from tps.schemas.common import ImageSource, PackageType, VersionProvenance
from tps.schemas.inventory import (
    BuildRef,
    ChartImageOverride,
    ChartVersion,
    ChartVersionImage,
    ServiceDraft,
    SoftwareProductDraft,
)
from tps.services import inventory, snapshot_hook


@dataclass
class Plan:
    products: list[SoftwareProductDraft] = field(default_factory=list[SoftwareProductDraft])
    services: list[ServiceDraft] = field(default_factory=list[ServiceDraft])
    lines: list[str] = field(default_factory=list[str])
    stops: list[str] = field(default_factory=list[str])  # plain software under a chart


def _product_draft(p: Any) -> SoftwareProductDraft:
    return SoftwareProductDraft.model_validate(p.model_dump(exclude={"meta"}))


def _name(products: dict[str, Any], pid: str) -> str:
    return products[pid].display_name if pid in products else pid


def plan(session: Session) -> Plan:
    out = Plan()
    products = {p.product_id: p for p in inventory.list_records(session, "software_product")}
    names = {
        pid: service_builds.container_name_for(p.image_repository, pid)
        for pid, p in products.items()
        if p.package_type == PackageType.IMAGE
    }
    cat = builds.catalog(products.values())
    # (chart product, version) → its images, from the first service that records them.
    versions: dict[tuple[str, str], list[ChartVersionImage]] = {}
    services: list[ServiceDraft] = []
    for s in inventory.list_records(session, "service"):
        draft = ServiceDraft.model_validate(s.model_dump(exclude={"meta"}))
        changed = False
        profiles = []
        for p in draft.component_profiles:
            charts = {c.chart_installation_id: c for c in p.chart_installations}
            owned = [i for i in p.installations if i.owner_chart_installation_id is not None]
            if not owned:
                profiles.append(p)
                continue
            changed = True
            new_charts = []
            for c in p.chart_installations:
                rows = [
                    i for i in owned if i.owner_chart_installation_id == c.chart_installation_id
                ]
                images: list[ChartVersionImage] = []
                for i in rows:
                    k = (i.product_id, (i.recorded_version or "").strip())
                    label = (
                        f"{s.service_id}: {products[c.product_id].display_name} {c.chart_version}"
                    )
                    if i.product_id not in names:
                        out.stops.append(
                            f"{label} has {_name(products, i.product_id)} "
                            "as software: record the image it runs as a build first (D-75)."
                        )
                        continue
                    if k not in cat.builds:
                        out.stops.append(
                            f"{label} deploys {builds.shown(k, names)}, which is not a build in "
                            "the catalog: add it on the image's Builds first."
                        )
                        continue
                    name = names[i.product_id]
                    n = 2
                    while any(x.name == name for x in images):
                        name, n = f"{names[i.product_id]}-{n}", n + 1
                    images.append(
                        ChartVersionImage(name=name, build=BuildRef(product_id=k[0], tag=k[1]))
                    )
                vkey = (c.product_id, c.chart_version.strip())
                own = dict(c.image_builds)
                if vkey not in versions:
                    versions[vkey] = images
                    out.lines.append(
                        f"{products[c.product_id].display_name} {vkey[1]}: images "
                        + (
                            ", ".join(
                                f"{x.name} ({builds.shown(builds.key(x.build), names)})"
                                for x in images
                            )
                            or "none"
                        )
                        + f" (from {s.service_id})"
                    )
                else:
                    defaults = {x.name: x for x in versions[vkey]}
                    for x in images:
                        d = defaults.get(x.name)
                        if d is None:
                            versions[vkey].append(x)
                            out.lines.append(
                                f"{products[c.product_id].display_name} {vkey[1]}: image {x.name} "
                                f"added (from {s.service_id})"
                            )
                        elif (
                            builds.key(d.build) != builds.key(x.build)
                            and d.build.product_id == x.build.product_id
                        ):
                            own[x.name] = ChartImageOverride(
                                tag=x.build.tag, provenance=VersionProvenance.MANUAL
                            )
                            out.lines.append(
                                f"{s.service_id}: {c.chart_installation_id} runs its own "
                                f"{x.name} {x.build.tag}"
                            )
                new_charts.append(c.model_copy(update={"image_builds": own}))
            kept = [i for i in p.installations if i.owner_chart_installation_id not in charts]
            out.lines.append(
                f'{s.service_id}: set "{p.display_name}" drops {len(p.installations) - len(kept)} '
                "chart-owned installations (now the chart version's images)"
            )
            profiles.append(
                p.model_copy(update={"installations": kept, "chart_installations": new_charts})
            )
        if changed:
            services.append(draft.model_copy(update={"component_profiles": profiles}))
    out.services = services

    for pid, p in products.items():
        if p.package_type != PackageType.HELM_CHART:
            continue
        draft = _product_draft(p)
        have = {v.version.strip() for v in draft.chart_versions}
        added = [
            ChartVersion(version=v, images=imgs)
            for (cp, v), imgs in versions.items()
            if cp == pid and v not in have
        ]
        source = ImageSource.EXTERNAL if draft.release_source else ImageSource.CUSTOM
        # Candidates no longer in the catalog would block the product's save.
        candidates = [c for c in draft.candidate_product_ids if c in products]
        gone = [c for c in draft.candidate_product_ids if c not in products]
        if gone:
            out.lines.append(
                f"{p.display_name}: drops matching candidates no longer in the catalog: "
                + ", ".join(gone)
            )
        if not added and source == draft.image_source and not gone:
            continue
        if source != draft.image_source:
            out.lines.append(f"{p.display_name}: {source.value} chart")
        out.products.append(
            draft.model_copy(
                update={
                    "chart_versions": [*draft.chart_versions, *added],
                    "image_source": source,
                    "candidate_product_ids": candidates,
                }
            )
        )
    return out


def apply(session: Session, p: Plan, user: CurrentUser) -> list[str]:
    """Write every draft in one transaction; the blocking issues found (nothing kept) or []."""
    targets: list[tuple[TargetType, str, Any]] = [
        *(("software_product", d.product_id, d) for d in p.products),
        *(("service", d.service_id, d) for d in p.services),
    ]
    try:
        for kind, rid, d in targets:
            row = inventory.load_row(session, kind, rid, for_update=True)
            assert row is not None
            inventory.write_draft(row, d, user)
            inventory.stamp(row, user, created=False)
            session.flush()
        problems = [m for kind, rid, d in targets for m in _check(session, kind, rid, d)]
        if problems:
            session.rollback()
            return problems
        session.commit()
    except BaseException:
        session.rollback()
        raise
    snapshot_hook.rebuild_after_save(session, user)
    return []


def _check(session: Session, kind: TargetType, rid: str, d: Any) -> list[str]:
    row = inventory.load_row(session, kind, rid)
    assert row is not None
    req = ChangeRequest(
        target_type=kind,
        target_id=rid,
        base_revision=row.revision,
        payload=d.model_dump(mode="json"),
    )
    ctx = inventory.build_context(session, kind, rid, target_exists=True)
    current = inventory.SCHEMA[kind](row)
    return [
        f"{kind} {rid}: {i.message}"
        for i in evaluate(req, current, ctx).preview.impacts
        if i.severity == "blocking"
    ]


def run(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--apply", action="store_true", help="write the changes listed")
    args = parser.parse_args(argv)
    user = get_current_user()
    with get_sessionmaker()() as session:
        p = plan(session)
        session.rollback()  # the reads' transaction; apply opens its own
        if p.stops:
            print("Nothing written: plain software is recorded under a chart:", file=sys.stderr)
            print("\n".join(f"  {m}" for m in p.stops), file=sys.stderr)
            return 1
        print("\n".join(p.lines) if p.lines else "Nothing to change.")
        if not p.products and not p.services:
            return 0
        if not args.apply:
            print("\nDry run: nothing written. Run again with --apply to write these changes.")
            return 0
        problems = apply(session, p, user)
        if problems:
            print("\nNothing written: the converted records would be blocked:", file=sys.stderr)
            print("\n".join(f"  {m}" for m in problems), file=sys.stderr)
            return 1
        print(
            f"\nWritten: {len(p.products)} chart products, {len(p.services)} services "
            f"(as {user.id}). The report snapshot was rebuilt."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
