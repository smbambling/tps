"""D-89, D-90: the Vulnerabilities report. Pure.

What is in scope (software something runs, each place it runs), the CPE a product maps to
and the NVD match string, which CVEs are kept (the window and the floor, KEV always), the
CVSS pick, each installation's version compared with NVD's ranges (In NVD's range, Outside
NVD's range, Can't tell), and each product's row and order from what is shown.
Vulnerabilities are their own dimension: nothing here feeds lifecycle, currency, bands,
findings, Where to focus's rules or order, or any card. D-91: the counts per record that
Summary's exposure panels and Where to focus's CVEs column show (and the page's record
filter) are computed here when read, never stored.
"""

import operator
import re
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Literal, cast

from tps.domain import versions
from tps.domain.versions import Version
from tps.schemas.common import PackageType
from tps.schemas.report import SoftwareRow
from tps.schemas.snapshot import ReportSnapshot
from tps.schemas.vulnerabilities import (
    CpeCandidate,
    CpeEntry,
    CpeRange,
    CveCounts,
    CvssScore,
    EpssScore,
    FailedRead,
    InstallationRange,
    KevEntry,
    NotCheckedRow,
    NvdCve,
    OsLeftOut,
    ProductReadResult,
    RangeState,
    Severity,
    ShownCve,
    VulnerabilitiesView,
    VulnerabilityRecord,
    VulnerabilityRow,
    VulnerabilityRun,
    WhereFilter,
    WhereKind,
)

WINDOW_MONTHS = 12
FLOOR = Severity.HIGH
NVD_CVE_PAGE = "https://nvd.nist.gov/vuln/detail/"
MAX_RANGES = 12

# --- 1. Scope: what runs ---


@dataclass(frozen=True)
class Installed:
    """D-90 §1, §2: one place a product runs and the version compared there: the recorded
    version, or for an overwritten tag (D-84) the version read from the image."""

    installation_id: str
    owner_type: Literal["platform", "instance"]
    record: str  # the service or platform
    instance: str | None
    version: str | None
    read_from_image: bool = False
    service_id: str | None = None  # an instance's service
    platform_id: str | None = None  # a platform's own installation
    in_image: bool = False  # D-95: a content of the container image (or build) it runs


@dataclass(frozen=True)
class ScopedProduct:
    product_id: str
    display_name: str
    operating_system: bool
    services: tuple[str, ...]
    platforms: tuple[str, ...]
    installations: tuple[Installed, ...] = ()


def in_scope(rows: Iterable[SoftwareRow]) -> list[ScopedProduct]:
    """D-89 §1: software products installed on a service or a platform, the Software page's
    rows (contents of images and charts included). Image and chart products themselves are
    left out: their contents are looked up. Names are sorted; the order is the name's.
    D-90 §1: each installation is kept with its version, once per place it runs."""
    out: list[ScopedProduct] = []
    for r in rows:
        if r.package_type != PackageType.SOFTWARE or r.installation_count == 0:
            continue
        services = {u.service_display_name for u in r.installations if u.service_display_name}
        platforms = {u.owner_display_name for u in r.installations if u.owner_type == "platform"}
        installed: dict[tuple[str, str], Installed] = {}
        for u in r.installations:
            i = u.installation
            read = i.read_version
            installed.setdefault(
                (u.owner_id, i.installation_id),
                Installed(
                    installation_id=i.installation_id,
                    owner_type=u.owner_type,
                    record=u.service_display_name or u.owner_display_name,
                    instance=u.owner_display_name if u.owner_type == "instance" else None,
                    version=read or i.recorded_version,
                    read_from_image=read is not None,
                    service_id=u.service_id if u.owner_type == "instance" else None,
                    platform_id=u.owner_id if u.owner_type == "platform" else None,
                    in_image=i.image_reference is not None or i.from_build is not None,
                ),
            )
        out.append(
            ScopedProduct(
                product_id=r.product_id,
                display_name=r.display_name,
                operating_system=r.operating_system,
                services=tuple(sorted(services, key=str.casefold)),
                platforms=tuple(sorted(platforms, key=str.casefold)),
                installations=tuple(
                    sorted(
                        installed.values(),
                        key=lambda x: (
                            x.owner_type != "instance",
                            x.record.casefold(),
                            (x.instance or "").casefold(),
                        ),
                    )
                ),
            )
        )
    out.sort(key=lambda p: p.display_name.casefold())
    return out


def outside_scope(requested: Sequence[str], scope: Collection[str]) -> list[str]:
    """Requested product IDs not in scope, in the order given, once each."""
    return list(dict.fromkeys(pid for pid in requested if pid not in scope))


# --- 2. Mapping: a CPE per product ---


class InvalidCpe(ValueError):
    pass


# A CPE 2.3 formatted-string component: letters, digits and `._-~`, or a backslash-escaped
# punctuation character (NVD writes `\!`). No wildcards: the vendor and product are exact.
_COMPONENT = re.compile(r"(?:[a-z0-9._\-~]|\\[^a-z0-9\s])+")
_PARTS = frozenset("aoh")
CpePart = Literal["a", "o", "h"]


def parse_cpe(text: str) -> str:
    """The stored `vendor:product` from what was typed: `isc:bind`, or a whole CPE 2.3 name
    pasted from NVD (`cpe:2.3:a:isc:bind:9.18.0:*:…`), whose version is dropped. Lowercased
    (NVD's dictionary is). Raises `InvalidCpe` with a message for the preview."""
    value = text.strip().lower()
    if value.startswith("cpe:2.3:"):
        fields = value.split(":")
        if len(fields) < 5 or fields[2] not in _PARTS:
            raise InvalidCpe(f"{text.strip()} is not a CPE 2.3 name (cpe:2.3:a:vendor:product).")
        vendor, product = fields[3], fields[4]
    elif value.startswith("cpe:/"):
        raise InvalidCpe("Use the CPE 2.3 form (cpe:2.3:a:vendor:product) or vendor:product.")
    else:
        bits = value.split(":")
        if len(bits) != 2:
            raise InvalidCpe(
                f"{text.strip()} is not a vendor and product. Write it as vendor:product, "
                "such as isc:bind."
            )
        vendor, product = bits
    for what, comp in (("vendor", vendor), ("product", product)):
        if comp in ("", "*", "-") or not _COMPONENT.fullmatch(comp):
            raise InvalidCpe(
                f"The {what} in {text.strip()} must be letters, digits, '.', '_', '-' or "
                "'~', with no wildcards."
            )
    return f"{vendor}:{product}"


def match_string(cpe: str, operating_system: bool) -> str:
    """D-89 §3: NVD's `virtualMatchString`, `o:` for a product marked Operating system
    (D-67), else `a:`."""
    return f"cpe:2.3:{'o' if operating_system else 'a'}:{cpe}:*"


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def cpe_candidates(
    entries: Iterable[CpeEntry], names: str | Sequence[str], limit: int = 10
) -> list[CpeCandidate]:
    """Find: NVD dictionary entries grouped by part, vendor and product. Exact first (the
    product, or vendor and product, spelled as one of the names: `RHEL`'s purpose "Red Hat
    Enterprise Linux" is `redhat:enterprise_linux`), then the most entries; deprecated
    entries count only when nothing else names the product."""
    wanted = {_squash(n) for n in ([names] if isinstance(names, str) else names)} - {""}
    groups: dict[tuple[str, str], list[CpeEntry]] = {}
    seen: set[str] = set()
    for e in entries:
        fields = e.cpe_name.split(":")
        if len(fields) < 5 or fields[2] not in _PARTS or e.cpe_name in seen:
            continue
        seen.add(e.cpe_name)
        groups.setdefault((fields[2], f"{fields[3]}:{fields[4]}"), []).append(e)
    out: list[CpeCandidate] = []
    for (part, cpe), items in groups.items():
        live = [e for e in items if not e.deprecated] or items
        title = next((e.title for e in live if e.title), None) or cpe
        vendor, product = cpe.split(":", 1)
        out.append(
            CpeCandidate(
                cpe=cpe,
                part=cast(CpePart, part),
                title=_strip_version(title),
                entries=len(live),
                exact=bool({_squash(product), _squash(vendor + product)} & wanted),
            )
        )
    out.sort(key=lambda c: (not c.exact, c.part == "h", -c.entries, c.cpe))
    return out[:limit]


_VERSIONISH = re.compile(r"\s+v?\d[\w.\-+]*(\s.*)?$")


def _strip_version(title: str) -> str:
    """`ISC BIND 9.18.0` → `ISC BIND`: the entry's title names one version."""
    return _VERSIONISH.sub("", title).strip() or title


# --- 3, 4. What is kept: the window and the floor ---


def severity(score: float) -> Severity | None:
    """CVSS v3.x / v4.0 qualitative rating of a base score (0 is None)."""
    if score >= 9.0:
        return Severity.CRITICAL
    if score >= 7.0:
        return Severity.HIGH
    if score >= 4.0:
        return Severity.MEDIUM
    if score > 0:
        return Severity.LOW
    return None


_SCORED_VERSIONS = ("4.0", "3.1", "3.0")


def best_score(scores: Iterable[CvssScore]) -> CvssScore | None:
    """D-89 §4: the highest CVSS v4.0 or v3.x base score NVD records, NVD's or the CNA's.
    A tie prefers NVD's own, then the newer CVSS version."""
    usable = [s for s in scores if s.version in _SCORED_VERSIONS and s.score > 0]
    if not usable:
        return None
    return max(usable, key=lambda s: (s.score, s.primary, s.version))


def window_start(on: date) -> date:
    """The first day kept: the same day `WINDOW_MONTHS` calendar months before."""
    months = on.year * 12 + on.month - 1 - WINDOW_MONTHS
    year, month = divmod(months, 12)
    month += 1
    for day in (on.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise AssertionError("unreachable")


_FLOOR_RANK = {Severity.LOW: 0, Severity.MEDIUM: 1, Severity.HIGH: 2, Severity.CRITICAL: 3}


@dataclass(frozen=True)
class Kept:
    cves: list[NvdCve]
    not_yet_scored: int


def keep(cves: Iterable[NvdCve], kev: Mapping[str, KevEntry], on: date) -> Kept:
    """D-89 §4: CVEs published in the window with a severity at or above the floor, plus any
    in KEV whatever its age or score. Rejected CVEs are dropped, and so is a CVE where NVD
    names the product only as where the vulnerable software runs (no vulnerable match for it,
    `ranges` empty: IBM's FTM "for Red Hat OpenShift"). A CVE in the window with no v3/v4
    score and not in KEV is counted as not yet scored, never kept."""
    start = window_start(on)
    kept: list[NvdCve] = []
    unscored = 0
    seen: set[str] = set()
    for c in cves:
        if c.cve_id in seen or c.status.casefold() == "rejected":
            continue
        seen.add(c.cve_id)
        if not c.ranges:
            continue
        if c.cve_id in kev:
            kept.append(c)
            continue
        if c.published < start:
            continue
        best = best_score(c.scores)
        if best is None:
            unscored += 1
            continue
        level = severity(best.score)
        if level is not None and _FLOOR_RANK[level] >= _FLOOR_RANK[FLOOR]:
            kept.append(c)
    return Kept(kept, unscored)


def affected(ranges: Iterable[CpeRange]) -> list[str]:
    """NVD's affected version ranges as text, once each: `from 9.18.0 before 9.18.28`,
    `9.16.1`, `before 9.11.37`, `all versions`. Never a claim about a version TPS records."""
    out: list[str] = []
    for r in ranges:
        fields = r.criteria.split(":")
        version = fields[5] if len(fields) > 5 else "*"
        update = fields[6] if len(fields) > 6 else "*"
        if version not in ("*", "-", ""):
            text = version if update in ("*", "-", "") else f"{version} {update}"
        else:
            bits = [
                f"from {r.start_including}" if r.start_including else "",
                f"after {r.start_excluding}" if r.start_excluding else "",
                f"through {r.end_including}" if r.end_including else "",
                f"before {r.end_excluding}" if r.end_excluding else "",
            ]
            text = " ".join(b for b in bits if b) or "all versions"
        # The software edition and target (`supported_preview`, `node.js`) when NVD names one.
        extra = [f for f in fields[9:11] if f not in ("*", "-", "")]
        if extra:
            text = f"{text} ({', '.join(e.replace('_', ' ') for e in extra)})"
        text = text.replace("\\", "")
        if text not in out:
            out.append(text)
    if len(out) > MAX_RANGES:
        return [*out[:MAX_RANGES], f"and {len(out) - MAX_RANGES} more ranges"]
    return out


def record(cve: NvdCve, kev: KevEntry | None, epss: EpssScore | None) -> VulnerabilityRecord:
    best = best_score(cve.scores)
    return VulnerabilityRecord(
        cve_id=cve.cve_id,
        url=f"{NVD_CVE_PAGE}{cve.cve_id}",
        published=cve.published,
        description=cve.description,
        score=best,
        severity=severity(best.score) if best else None,
        kev=kev,
        epss=epss,
        affected=affected(cve.ranges),
        ranges=list(cve.ranges),
    )


# --- 5. D-90: the version you run against NVD's ranges ---

_ANY = ("*", "")
_BIG = 1 << 30  # stands for "any number" past an installed version's last part
# CPE 2.3 fields that make an entry narrower than a version: update, edition, sw_edition,
# target_sw, target_hw (language and other say nothing of what runs).
_NARROWING = ((6, "update"), (7, "edition"), (9, "edition"), (10, "target"), (11, "target"))

Tri = bool | None  # True, False, or None: can't tell
_Holds = Callable[[tuple[int, ...], tuple[int, ...]], bool]


@dataclass(frozen=True)
class Judged:
    state: RangeState
    reason: str | None = None


IN = Judged("in_range")
OUT = Judged("outside")


def _unescape(text: str) -> str:
    return text.replace("\\", "")


def _bounds(v: Version, bound: Version) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """The installed version as the lowest and highest versions it may stand for, against
    a bound: `3.12` against `3.12.5` is anything from 3.12.0 to 3.12.∞ (D-90 §2)."""
    width = max(len(v.numbers), len(bound.numbers), 1)
    revision = v.key[-1]
    lo = (*v.numbers, *(0,) * (width - len(v.numbers)), revision)
    if len(v.numbers) < len(bound.numbers):
        hi = (*v.numbers, *(_BIG,) * (width - len(v.numbers)), _BIG)
    else:
        hi = lo
    return lo, hi


def _key(bound: Version, width: int) -> tuple[int, ...]:
    return (*bound.numbers, *(0,) * (width - len(bound.numbers)), bound.key[-1])


def _test(
    v: Version, bound: Version, holds: Callable[[tuple[int, ...], tuple[int, ...]], bool]
) -> Tri:
    lo, hi = _bounds(v, bound)
    b = _key(bound, len(lo) - 1)
    # A pre-release on either side of an equal version can't be ordered from the numbers.
    if (v.prerelease or bound.prerelease) and lo[:-1] == b[:-1]:
        return None
    at_lo, at_hi = holds(lo, b), holds(hi, b)
    return at_lo if at_lo == at_hi else None


def _all(values: Iterable[Tri]) -> Tri:
    out: Tri = True
    for x in values:
        if x is False:
            return False
        if x is None:
            out = None
    return out


def judge_range(version: str | None, r: CpeRange, operating_system: bool) -> Judged:
    """D-90 §2-4: one vulnerable match of NVD against one installed version. An entry with
    an update, edition or target field (`9.10.2:p1`, `supported_preview`) is never In range:
    where its version matches it is Can't tell; where the version is outside it, Outside."""
    fields = [_unescape(f) for f in r.criteria.split(":")]
    judged = _judge_version(version, r, fields, operating_system)
    if judged.state != "in_range":
        return judged
    for index, what in _NARROWING:
        if len(fields) > index and fields[index] not in (*_ANY, "-"):
            article = "an" if what in ("update", "edition") else "a"
            return Judged("cant_tell", f"NVD's entry names {article} {what} ({fields[index]})")
    return judged


def _judge_version(
    version: str | None, r: CpeRange, fields: Sequence[str], operating_system: bool
) -> Judged:
    if not version or not version.strip():
        return Judged("cant_tell", "No version recorded")
    v = versions.parse(version)
    if v is None:
        return Judged("cant_tell", f"TPS can't read {version} as a version")
    exact = fields[5] if len(fields) > 5 else "*"
    if exact not in _ANY:
        if exact == "-":
            return Judged("cant_tell", "NVD's entry names no version")
        e = versions.parse(exact)
        if e is None:
            return Judged("cant_tell", f"TPS can't read NVD's version {exact}")
        if operating_system:
            # D-90 §3: an operating system's exact version names its whole major line.
            return IN if v.numbers[0] == e.numbers[0] else OUT
        if len(e.numbers) < len(v.numbers) and versions.in_line(v, e.numbers):
            return Judged("cant_tell", f"NVD names {exact}, less precise than {version}")
        if len(v.numbers) < len(e.numbers) and versions.in_line(e, v.numbers):
            return Judged("cant_tell", f"{version} is less precise than NVD's {exact}")
        if (v.prerelease or e.prerelease) and v.key[:-1] == e.key[:-1]:
            return Judged("cant_tell", f"TPS can't order {version} and NVD's {exact}")
        return IN if v.key == e.key else OUT
    bounds: list[tuple[str | None, _Holds]] = [
        (r.start_including, operator.ge),
        (r.start_excluding, operator.gt),
        (r.end_including, operator.le),
        (r.end_excluding, operator.lt),
    ]
    given = [(text, holds) for text, holds in bounds if text]
    if not given:
        return Judged("cant_tell", "NVD lists all versions")
    tests: list[Tri] = []
    for text, holds in given:
        b = versions.parse(text)
        if b is None:
            return Judged("cant_tell", f"TPS can't read NVD's bound {text}")
        tests.append(_test(v, b, holds))
    verdict = _all(tests)
    if verdict is None:
        return Judged("cant_tell", f"{version} is less precise than NVD's bounds")
    return IN if verdict else OUT


def judge(version: str | None, ranges: Sequence[CpeRange] | None, operating_system: bool) -> Judged:
    """D-90: a CVE's matches for the product are alternatives: In range on any, else Can't
    tell on any (its first reason), else Outside. No stored ranges (M77) is Can't tell."""
    if ranges is None:
        return Judged("cant_tell", "Kept before ranges were stored; Refresh vulnerabilities")
    if not ranges:
        return Judged("cant_tell", "NVD lists no range for the product")
    unsure: Judged | None = None
    for r in ranges:
        j = judge_range(version, r, operating_system)
        if j.state == "in_range":
            return IN
        if j.state == "cant_tell" and unsure is None:
            unsure = j
    return unsure or OUT


def shown_cve(rec: VulnerabilityRecord, p: ScopedProduct) -> ShownCve:
    """The CVE with its state on each installation and overall."""
    per: list[InstallationRange] = []
    for i in p.installations:
        j = judge(i.version, rec.ranges, p.operating_system)
        per.append(
            InstallationRange(
                installation_id=i.installation_id,
                owner_type=i.owner_type,
                record=i.record,
                instance=i.instance,
                version=i.version,
                read_from_image=i.read_from_image,
                state=j.state,
                reason=j.reason,
            )
        )
    states = {x.state for x in per}
    state: RangeState = (
        "in_range"
        if "in_range" in states
        else "cant_tell"
        if "cant_tell" in states or not per
        else "outside"
    )
    return ShownCve(**rec.model_dump(), state=state, installations=per)


# --- 6. The page: rows and their order ---


def cve_order(r: VulnerabilityRecord) -> tuple[bool, float, int]:
    """KEV first, then the highest score, then the newest."""
    return (r.kev is None, -(r.score.score if r.score else 0.0), -r.published.toordinal())


@dataclass(frozen=True)
class ProductRead:
    """A product's last clean NVD read (stored per product)."""

    cpe: str
    read_at: datetime
    not_yet_scored: int


def rows(
    scope: Sequence[ScopedProduct],
    cpes: Mapping[str, str | None],
    records: Mapping[str, Sequence[VulnerabilityRecord]],
    reads: Mapping[str, ProductRead],
    run: VulnerabilityRun | None,
    *,
    outside: bool = False,
) -> tuple[list[VulnerabilityRow], list[NotCheckedRow]]:
    """One row per mapped product in scope, ordered: a KEV CVE first, then the highest
    score, then the newest, then products never read, by name. A read made for another CPE
    than the one set now no longer applies. Unmapped products are Not checked. D-90 §5: the
    counts, Highest, Newest and order follow the CVEs shown: In range or Can't tell, and
    with `outside` the rest too; a row with nothing shown stays."""
    failed = {r.product_id: r.message for r in (run.results if run else []) if r.status == "failed"}
    out: list[VulnerabilityRow] = []
    not_checked: list[NotCheckedRow] = []
    for p in scope:
        cpe = cpes.get(p.product_id)
        if not cpe:
            not_checked.append(
                NotCheckedRow(
                    product_id=p.product_id,
                    display_name=p.display_name,
                    operating_system=p.operating_system,
                    services=list(p.services),
                    platforms=list(p.platforms),
                )
            )
            continue
        read = reads.get(p.product_id)
        current = read is not None and read.cpe == cpe
        judged = sorted(
            (shown_cve(c, p) for c in (records.get(p.product_id, ()) if current else ())),
            key=cve_order,
        )
        hidden = [c for c in judged if c.state == "outside"]
        cves = judged if outside else [c for c in judged if c.state != "outside"]
        in_range = {
            (i.installation_id, i.record, i.instance)
            for c in cves
            for i in c.installations
            if i.state == "in_range"
        }
        best = max((c.score for c in cves if c.score), key=lambda s: s.score, default=None)
        out.append(
            VulnerabilityRow(
                product_id=p.product_id,
                display_name=p.display_name,
                cpe=cpe,
                operating_system=p.operating_system,
                services=list(p.services),
                platforms=list(p.platforms),
                advisory_count=len(cves),
                exploited_count=sum(1 for c in cves if c.kev),
                critical_count=sum(1 for c in cves if c.severity == Severity.CRITICAL),
                highest_score=best.score if best else None,
                highest_severity=severity(best.score) if best else None,
                newest=max((c.published for c in cves), default=None),
                read_at=read.read_at if current and read else None,
                failed=failed.get(p.product_id),
                not_yet_scored=read.not_yet_scored if current and read else 0,
                installation_count=len(p.installations),
                in_range_installations=len(in_range),
                outside_count=len(hidden),
                kev_outside=[c.cve_id for c in hidden if c.kev],
                cves=cves,
            )
        )
    out.sort(key=row_order)
    return out, not_checked


def row_order(r: VulnerabilityRow) -> tuple[bool, bool, float, int, str]:
    return (
        r.read_at is None,
        r.exploited_count == 0,
        -(r.highest_score or 0.0),
        -(r.newest.toordinal() if r.newest else 0),
        r.display_name.casefold(),
    )


def _matches(r: VulnerabilityRow, q: str) -> bool:
    needle = q.casefold()
    texts = [r.display_name, r.cpe, *r.services, *r.platforms, *(c.cve_id for c in r.cves)]
    return any(needle in t.casefold() for t in texts)


def view(
    scope: Sequence[ScopedProduct],
    cpes: Mapping[str, str | None],
    records: Mapping[str, Sequence[VulnerabilityRecord]],
    reads: Mapping[str, ProductRead],
    run: VulnerabilityRun | None,
    *,
    q: str | None = None,
    exploited: bool = False,
    critical: bool = False,
    outside: bool = False,
    where: Where | None = None,
) -> VulnerabilitiesView:
    """The page: search narrows rows and Not checked (and the chips' counts); the Exploited
    and Critical chips narrow rows only; Show outside range (D-90 §5) adds the CVEs outside
    NVD's range to every row. D-91 §5: `where` keeps only one record's installations, so
    rows, Not checked, Where you run it and every count follow it."""
    if where is not None:
        scope = narrow(scope, where)
    all_rows, not_checked = rows(scope, cpes, records, reads, run, outside=outside)
    note = None
    if where is not None:
        all_rows = [
            r.model_copy(update={"left_out_of_service": True}) if leaves_out(r, where) else r
            for r in all_rows
        ]
        by_id = {p.product_id: p for p in scope}
        names = [_os_name(by_id[r.product_id]) for r in all_rows if r.left_out_of_service]
        if names:
            note = (
                f"Summary and Where to focus leave {' and '.join(names)} out of this "
                "service's CVE counts: NVD ties a distro to every CVE it issued an "
                "advisory for, whatever package it is in."
            )
    text = (q or "").strip()
    shown = [r for r in all_rows if _matches(r, text)] if text else all_rows
    if text:
        needle = text.casefold()
        not_checked = [
            n
            for n in not_checked
            if any(needle in t.casefold() for t in (n.display_name, *n.services, *n.platforms))
        ]
    counts = Counter(
        k
        for r in shown
        for k, on in (("exploited", r.exploited_count > 0), ("critical", r.critical_count > 0))
        if on
    )
    hidden = sum(r.outside_count for r in shown)
    if exploited:
        shown = [r for r in shown if r.exploited_count > 0]
    if critical:
        shown = [r for r in shown if r.critical_count > 0]
    return VulnerabilitiesView(
        rows=shown,
        not_checked=not_checked,
        run=run,
        window_months=WINDOW_MONTHS,
        floor=FLOOR,
        in_scope=len(scope),
        mapped_count=len(all_rows),
        exploited_rows=counts["exploited"],
        critical_rows=counts["critical"],
        q=text or None,
        exploited=exploited,
        critical=critical,
        outside=outside,
        outside_cves=hidden,
        where=where.filter if where else None,
        left_out_note=note,
    )


def run_counts(results: Sequence[ProductReadResult]) -> int:
    """Failed reads in a run."""
    return sum(1 for r in results if r.status == "failed")


# --- 7. One record's installations (D-91) ---


@dataclass(frozen=True)
class Stored:
    """What the counts read: the scope (from the snapshot) and the stored reads."""

    scope: Sequence[ScopedProduct]
    cpes: Mapping[str, str | None]
    records: Mapping[str, Sequence[VulnerabilityRecord]]
    reads: Mapping[str, ProductRead]
    run: VulnerabilityRun | None = None


@dataclass(frozen=True)
class Where:
    """D-91 §5: a service's own installations, a platform's own layers, or the own layers of
    the platforms a service's instances run on."""

    kind: WhereKind
    record_id: str
    label: str
    hosts: frozenset[str] = frozenset()

    @property
    def value(self) -> str:
        return f"{self.kind}:{self.record_id}"

    @property
    def filter(self) -> WhereFilter:
        return WhereFilter(
            value=self.value, kind=self.kind, record_id=self.record_id, label=self.label
        )


def for_service(service_id: str, name: str) -> Where:
    return Where("service", service_id, f"Service: {name}")


def for_platform(platform_id: str, name: str) -> Where:
    return Where("platform", platform_id, f"Platform: {name}")


def for_hosts(service_id: str, name: str, hosts: Iterable[str]) -> Where:
    return Where("hosts", service_id, f"Hosts of {name}", frozenset(hosts))


class UnknownWhere(ValueError):
    pass


def where_in(snap: ReportSnapshot, text: str) -> Where:
    """`service:<id>`, `platform:<id>` or `hosts:<service id>` against the snapshot's
    records; anything else is UnknownWhere."""
    kind, _, record_id = text.partition(":")
    if kind in ("service", "hosts"):
        for s in snap.services:
            if s.service_id == record_id:
                if kind == "service":
                    return for_service(s.service_id, s.display_name)
                hosts = (i.hosting_platform_id for i in s.instances)
                return for_hosts(s.service_id, s.display_name, hosts)
    elif kind == "platform":
        for p in snap.platforms:
            if p.platform_id == record_id:
                return for_platform(p.platform_id, p.display_name)
    raise UnknownWhere(f"No such record: {text}")


def holds(i: Installed, w: Where) -> bool:
    if w.kind == "service":
        return i.owner_type == "instance" and i.service_id == w.record_id
    if i.owner_type != "platform":
        return False
    return i.platform_id == w.record_id if w.kind == "platform" else i.platform_id in w.hosts


def _names(kept: Iterable[Installed], owner: str) -> tuple[str, ...]:
    return tuple(sorted({i.record for i in kept if i.owner_type == owner}, key=str.casefold))


def narrow(scope: Iterable[ScopedProduct], w: Where) -> list[ScopedProduct]:
    """The products that run at `w`, each with only those installations."""
    out: list[ScopedProduct] = []
    for p in scope:
        kept = tuple(i for i in p.installations if holds(i, w))
        if kept:
            out.append(
                replace(
                    p,
                    installations=kept,
                    services=_names(kept, "instance"),
                    platforms=_names(kept, "platform"),
                )
            )
    return out


def counts(stored: Stored, w: Where) -> CveCounts:
    """D-91 §3: each kept CVE once, In NVD's range on any installation at `w`; Can't tell
    apart (never In range anywhere here); Outside never counts. Products with no CPE are not
    checked; a mapped product not read yet is never counted as having none. D-95: a
    service's counts leave out its mapped operating systems (a container build's distro),
    each reported in `os_left_out`; hosts and platforms keep theirs."""
    scope = narrow(stored.scope, w)
    if not scope:
        return CveCounts(where=w.value, status="no_software")
    found, not_checked = rows(scope, stored.cpes, stored.records, stored.reads, stored.run)
    left = [r for r in found if leaves_out(r, w)]
    kept = [r for r in found if not leaves_out(r, w)]
    cves = [c for r in kept for c in r.cves]
    in_range = list(dict.fromkeys(c.cve_id for c in cves if c.state == "in_range"))
    kev = list(dict.fromkeys(c.cve_id for c in cves if c.state == "in_range" and c.kev))
    unsure = list(
        dict.fromkeys(c.cve_id for c in cves if c.state == "cant_tell" and c.cve_id not in in_range)
    )
    read = [r.read_at for r in kept if r.read_at]
    # A service whose only mapped products are operating systems reads 0 once they are read.
    basis = [r.read_at for r in (kept or left) if r.read_at]
    status: Literal["counted", "not_read", "not_checked"] = (
        "not_checked" if not found else "not_read" if not basis else "counted"
    )
    by_id = {p.product_id: p for p in scope}
    os_left_out = [_left_out(r, by_id[r.product_id]) for r in left]
    return CveCounts(
        where=w.value,
        status=status,
        in_range=len(in_range),
        exploited=len(kev),
        exploited_ids=kev,
        cant_tell=len(unsure),
        cant_tell_ids=unsure,
        not_checked=len(not_checked),
        not_checked_names=[n.display_name for n in not_checked],
        not_read=len(kept) - len(read),
        read_at=max(read or basis, default=None),
        # D-92 §2: a failed last read keeps the product's older CVEs (or none, never read).
        failed=[
            FailedRead(display_name=r.display_name, message=r.failed, kept_from=r.read_at)
            for r in sorted(kept, key=lambda r: r.display_name.casefold())
            if r.failed is not None
        ],
        os_left_out=os_left_out,
        os_left_out_note=_left_out_note(os_left_out),
    )


def leaves_out(r: VulnerabilityRow, w: Where) -> bool:
    """D-95: a service's counts leave out an operating system among its installations."""
    return w.kind == "service" and r.operating_system


def _os_name(p: ScopedProduct) -> str:
    """`Debian 12` (its versions at the record, `Debian 12 and 13`)."""
    versions = sorted({i.version for i in p.installations if i.version}, key=str.casefold)
    return f"{p.display_name} {' and '.join(versions)}" if versions else p.display_name


def _left_out(r: VulnerabilityRow, p: ScopedProduct) -> OsLeftOut:
    """D-95: one operating system a service's counts leave out, with what it would add."""
    image = any(i.in_image for i in p.installations)
    instance = not all(i.in_image for i in p.installations)
    place: Literal["image", "instance", "both"] = (
        "both" if image and instance else "image" if image else "instance"
    )
    in_range = {c.cve_id for c in r.cves if c.state == "in_range"}
    return OsLeftOut(
        product_id=r.product_id,
        name=_os_name(p),
        place=place,
        read=r.read_at is not None,
        in_range=len(in_range),
        exploited=sum(1 for c in r.cves if c.state == "in_range" and c.kev),
    )


_PLACE = {
    "image": "the OS of a container image",
    "instance": "the OS installed on an instance",
    "both": "the OS of a container image and of an instance",
}


def left_out_phrase(o: OsLeftOut) -> str:
    """`Debian 12, the OS of a container image (24 in range, 17 exploited)`."""
    if not o.read:
        what = "not read yet"
    else:
        what = f"{o.in_range} in range"
        if o.exploited:
            what += f", {o.exploited} exploited"
    return f"{o.name}, {_PLACE[o.place]} ({what})"


def _left_out_note(left: Sequence[OsLeftOut]) -> str | None:
    if not left:
        return None
    return "Not counted: " + "; ".join(left_out_phrase(o) for o in left) + "."


def not_checked_count(
    stored: Stored,
    *,
    services: Collection[str] | None = None,
    platforms: Collection[str] | None = None,
) -> int:
    """D-91 §4, the data gaps line: products with no CPE set that run on these services'
    instances or these platforms (everything in scope when both are None)."""

    def held(i: Installed) -> bool:
        if services is None and platforms is None:
            return True
        if i.owner_type == "instance":
            return services is not None and i.service_id in services
        return platforms is not None and i.platform_id in platforms

    return sum(
        1
        for p in stored.scope
        if not stored.cpes.get(p.product_id) and any(held(i) for i in p.installations)
    )
