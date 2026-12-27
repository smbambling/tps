"""One-off data conversion for D-42: Helm charts move from instances to software sets.

Run between the two migrations (`chart_installations.profile_id` added, `instance_id`
not yet dropped):

    alembic upgrade 4c74a30c1e72
    python -m tps.maintenance.charts_to_sets
    alembic upgrade head

Each chart moves onto its instance's set. Instances that share a set but had different
charts are split: the first group (in instance order) keeps the set, every other group
gets a copy, so each instance keeps exactly the software and charts it had. Instances in
one group whose charts were equal copies keep one copy; the software those charts owned
points at the kept chart. Tables are reflected, so this does not depend on the ORM models.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import MetaData, Table, delete, insert, select, update

from tps.db.session import get_engine
from tps.domain.ids import unique_id

ChartKey = tuple[str, str, str, str, str | None]


@dataclass(frozen=True)
class Chart:
    chart_installation_id: str
    instance_id: str
    product_id: str
    chart_version: str
    release_name: str
    namespace: str
    repo_url_override: str | None

    @property
    def key(self) -> ChartKey:
        return (
            self.product_id,
            self.chart_version,
            self.release_name,
            self.namespace,
            self.repo_url_override,
        )


@dataclass
class Plan:
    """What to change for one service."""

    # chart ID → set it now belongs to
    chart_profile: dict[str, str] = field(default_factory=dict)
    # duplicate chart IDs to delete (equal copies on instances of one group)
    drop_charts: list[str] = field(default_factory=list)
    # new set ID → (source set ID, display name, chart IDs whose owned software it takes)
    new_profiles: dict[str, tuple[str, str, set[str]]] = field(default_factory=dict)
    # instance ID → its new set
    instance_profile: dict[str, str] = field(default_factory=dict)
    # (set ID, old owner chart ID) → new owner chart ID
    owner_remap: dict[tuple[str, str], str] = field(default_factory=dict)
    # set ID → owner chart IDs whose software leaves it (owned by another group's charts)
    drop_owned: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))


def plan(
    instances: list[tuple[str, str, str]],
    charts: list[Chart],
    profile_names: dict[str, str],
    taken_profile_ids: set[str],
) -> Plan:
    """`instances` are (instance_id, display_name, profile_id) in order. Pure."""
    out = Plan()
    by_instance: dict[str, list[Chart]] = defaultdict(list)
    for c in charts:
        by_instance[c.instance_id].append(c)
    users: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for iid, name, pid in instances:
        users[pid].append((iid, name))
    taken = set(taken_profile_ids)

    for pid, members in users.items():
        groups: dict[tuple[ChartKey, ...], list[tuple[str, str]]] = {}
        for iid, name in members:
            sig = tuple(sorted(c.key for c in by_instance[iid]))
            groups.setdefault(sig, []).append((iid, name))
        for n, group in enumerate(groups.values()):
            group_charts = {c.chart_installation_id for iid, _ in group for c in by_instance[iid]}
            target = pid
            if n > 0:
                target = unique_id(f"{pid}-{group[0][0]}", taken)
                taken.add(target)
                names = ", ".join(name for _, name in group)
                out.new_profiles[target] = (
                    pid,
                    f"{profile_names.get(pid, pid)} ({names})",
                    group_charts,
                )
                out.drop_owned[pid] |= group_charts
                for iid, _ in group:
                    out.instance_profile[iid] = target
            kept = {c.key: c.chart_installation_id for c in by_instance[group[0][0]]}
            for cid in kept.values():
                out.chart_profile[cid] = target
            for iid, _ in group[1:]:
                for c in by_instance[iid]:
                    out.drop_charts.append(c.chart_installation_id)
                    out.owner_remap[(target, c.chart_installation_id)] = kept[c.key]
    return out


def run() -> int:
    engine = get_engine()
    meta = MetaData()
    with engine.begin() as conn:
        t_charts = Table("chart_installations", meta, autoload_with=conn)
        if "instance_id" not in t_charts.c or "profile_id" not in t_charts.c:
            print("Nothing to do: run between the two D-42 migrations.", file=sys.stderr)
            return 1
        t_inst = Table("service_instances", meta, autoload_with=conn)
        t_prof = Table("component_profiles", meta, autoload_with=conn)
        t_sw = Table("software_installations", meta, autoload_with=conn)

        all_profile_ids = set(conn.scalars(select(t_prof.c.profile_id)))
        names = {r.profile_id: r.display_name for r in conn.execute(select(t_prof))}
        profile_rows = {r.profile_id: r for r in conn.execute(select(t_prof))}
        services = sorted(set(conn.scalars(select(t_inst.c.service_id))))
        moved = 0
        for sid in services:
            inst_rows = conn.execute(
                select(t_inst).where(t_inst.c.service_id == sid).order_by(t_inst.c.position)
            ).all()
            ids = [r.instance_id for r in inst_rows]
            chart_rows = conn.execute(select(t_charts).where(t_charts.c.instance_id.in_(ids))).all()
            charts = [
                Chart(
                    c.chart_installation_id,
                    c.instance_id,
                    c.product_id,
                    c.chart_version,
                    c.release_name,
                    c.namespace,
                    c.repo_url_override,
                )
                for c in chart_rows
            ]
            p = plan(
                [(r.instance_id, r.display_name, r.component_profile_id) for r in inst_rows],
                charts,
                names,
                all_profile_ids,
            )
            all_profile_ids |= set(p.new_profiles)
            for new_id, (src, name, owned) in p.new_profiles.items():
                src_row = profile_rows[src]
                conn.execute(
                    insert(t_prof).values(
                        profile_id=new_id,
                        service_id=src_row.service_id,
                        display_name=name,
                        position=src_row.position,
                    )
                )
                for sw in conn.execute(select(t_sw).where(t_sw.c.profile_id == src)).all():
                    owner = sw.owner_chart_installation_id
                    if owner is not None and owner not in owned:
                        continue  # another group's chart software stays with that group
                    row = {k: v for k, v in sw._mapping.items() if k != "pk"}
                    row["profile_id"] = new_id
                    if owner is not None:
                        row["owner_chart_installation_id"] = p.owner_remap.get(
                            (new_id, owner), owner
                        )
                    conn.execute(insert(t_sw).values(**row))
            for pid, owners in p.drop_owned.items():
                conn.execute(
                    delete(t_sw).where(
                        t_sw.c.profile_id == pid, t_sw.c.owner_chart_installation_id.in_(owners)
                    )
                )
            for (pid, old), new in p.owner_remap.items():
                if pid in p.new_profiles:
                    continue  # set while copying
                conn.execute(
                    update(t_sw)
                    .where(t_sw.c.profile_id == pid, t_sw.c.owner_chart_installation_id == old)
                    .values(owner_chart_installation_id=new)
                )
            for iid, pid in p.instance_profile.items():
                conn.execute(
                    update(t_inst)
                    .where(t_inst.c.instance_id == iid)
                    .values(component_profile_id=pid)
                )
            if p.drop_charts:
                conn.execute(
                    delete(t_charts).where(t_charts.c.chart_installation_id.in_(p.drop_charts))
                )
            for cid, pid in p.chart_profile.items():
                conn.execute(
                    update(t_charts)
                    .where(t_charts.c.chart_installation_id == cid)
                    .values(profile_id=pid)
                )
                moved += 1
        print(f"Moved {moved} chart installations onto software sets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
