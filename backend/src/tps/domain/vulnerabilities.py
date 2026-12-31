"""D-89: the Vulnerabilities report. Pure.

What is in scope (software something runs), the CPE a product maps to and the NVD match
string, which CVEs are kept (the window and the floor, KEV always), the CVSS pick, and each
product's row and order. Vulnerabilities are their own dimension: nothing here feeds
lifecycle, currency, bands, findings, Where to focus or any card.
"""

import re
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, cast

from tps.schemas.common import PackageType
from tps.schemas.report import SoftwareRow
from tps.schemas.vulnerabilities import (
    CpeCandidate,
    CpeEntry,
    CpeRange,
    CvssScore,
    EpssScore,
    KevEntry,
    NotCheckedRow,
    NvdCve,
    ProductReadResult,
    Severity,
    VulnerabilitiesView,
    VulnerabilityRecord,
    VulnerabilityRow,
    VulnerabilityRun,
)

WINDOW_MONTHS = 12
FLOOR = Severity.HIGH
NVD_CVE_PAGE = "https://nvd.nist.gov/vuln/detail/"
MAX_RANGES = 12

# --- 1. Scope: what runs ---


@dataclass(frozen=True)
class ScopedProduct:
    product_id: str
    display_name: str
    operating_system: bool
    services: tuple[str, ...]
    platforms: tuple[str, ...]


def in_scope(rows: Iterable[SoftwareRow]) -> list[ScopedProduct]:
    """D-89 §1: software products installed on a service or a platform, the Software page's
    rows (contents of images and charts included). Image and chart products themselves are
    left out: their contents are looked up. Names are sorted; the order is the name's."""
    out: list[ScopedProduct] = []
    for r in rows:
        if r.package_type != PackageType.SOFTWARE or r.installation_count == 0:
            continue
        services = {u.service_display_name for u in r.installations if u.service_display_name}
        platforms = {u.owner_display_name for u in r.installations if u.owner_type == "platform"}
        out.append(
            ScopedProduct(
                product_id=r.product_id,
                display_name=r.display_name,
                operating_system=r.operating_system,
                services=tuple(sorted(services, key=str.casefold)),
                platforms=tuple(sorted(platforms, key=str.casefold)),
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
    )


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
) -> tuple[list[VulnerabilityRow], list[NotCheckedRow]]:
    """One row per mapped product in scope, ordered: a KEV CVE first, then the highest
    score, then the newest, then products never read, by name. A read made for another CPE
    than the one set now no longer applies. Unmapped products are Not checked."""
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
        cves = sorted(records.get(p.product_id, ()) if current else (), key=cve_order)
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
) -> VulnerabilitiesView:
    """The page: search narrows rows and Not checked (and the chips' counts); the Exploited
    and Critical chips narrow rows only."""
    all_rows, not_checked = rows(scope, cpes, records, reads, run)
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
    )


def run_counts(results: Sequence[ProductReadResult]) -> int:
    """Failed reads in a run."""
    return sum(1 for r in results if r.status == "failed")
