"""D-89: known vulnerabilities for the software TPS records, from NVD with CISA KEV and
FIRST EPSS. Its own dimension: never a lifecycle, currency, band, finding or card input."""

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field

from tps.schemas.common import StrictModel


class Severity(StrEnum):
    """CVSS v3.x / v4.0 qualitative severity of a base score."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# --- Normalized provider data (NVD, CISA KEV, FIRST EPSS) ---


class CvssScore(StrictModel):
    version: str  # "4.0", "3.1" or "3.0"
    score: float
    source: str | None = None  # who scored it: nvd@nist.gov or the CNA
    primary: bool = False  # NVD's "Primary" metric (NVD itself), else "Secondary" (a CNA)


class CpeRange(StrictModel):
    """One vulnerable `cpeMatch` of a CVE's configurations, for this product only."""

    criteria: str
    start_including: str | None = None
    start_excluding: str | None = None
    end_including: str | None = None
    end_excluding: str | None = None


class NvdCve(StrictModel):
    cve_id: str
    published: date
    status: str = ""  # NVD's vulnStatus: Analyzed, Awaiting Analysis, Rejected, …
    description: str = ""
    scores: list[CvssScore] = Field(default_factory=list[CvssScore])
    ranges: list[CpeRange] = Field(default_factory=list[CpeRange])


class KevEntry(StrictModel):
    cve_id: str
    date_added: date
    due_date: date | None = None
    ransomware: bool = False  # CISA's knownRansomwareCampaignUse is "Known"


class EpssScore(StrictModel):
    cve_id: str
    probability: float
    percentile: float
    scored_on: date | None = None


class CpeEntry(StrictModel):
    """One NVD CPE dictionary entry (a product and version) from a keyword search."""

    cpe_name: str  # cpe:2.3:a:isc:bind:9.18.0:*:*:*:*:*:*:*
    title: str | None = None
    deprecated: bool = False


# --- Stored and shown ---


class VulnerabilityRecord(StrictModel):
    """A kept CVE for one product, as stored at refresh (KEV and EPSS joined then)."""

    cve_id: str
    url: str
    published: date
    description: str = ""
    score: CvssScore | None = None
    severity: Severity | None = None
    kev: KevEntry | None = None
    epss: EpssScore | None = None
    affected: list[str] = Field(
        default_factory=list[str], description="NVD's affected version ranges as text."
    )
    ranges: list[CpeRange] | None = Field(
        default=None,
        description="D-90: NVD's vulnerable matches for the product, structured. None for a "
        "record kept before they were stored (M77): Can't tell until the next refresh.",
    )


RangeState = Literal["in_range", "outside", "cant_tell"]


class InstallationRange(StrictModel):
    """D-90: one place the product runs, compared with a CVE's ranges in NVD."""

    installation_id: str
    owner_type: Literal["platform", "instance"]
    record: str = Field(description="The service or platform, by name.")
    instance: str | None = Field(default=None, description="The service instance, by name.")
    version: str | None = Field(description="The version compared.")
    read_from_image: bool = Field(
        default=False, description="D-84: the version read from an overwritten tag's image."
    )
    state: RangeState
    reason: str | None = Field(default=None, description="Why Can't tell.")


class ShownCve(VulnerabilityRecord):
    """A kept CVE as the page shows it: its state per installation (D-90)."""

    state: RangeState = Field(
        description="In NVD's range on any installation, else Can't tell on any, else Outside."
    )
    installations: list[InstallationRange] = Field(default_factory=list[InstallationRange])


class CpeCandidate(StrictModel):
    """Find (D-89 §2): a vendor and product from NVD's CPE dictionary, never set by itself."""

    cpe: str  # vendor:product, as stored in `nvd_cpe`
    part: Literal["a", "o", "h"]
    title: str
    entries: int = Field(description="Dictionary entries (versions) NVD lists for it.")
    exact: bool = Field(description="Its product name is the product's name.")


class CpeCandidates(StrictModel):
    query: str
    candidates: list[CpeCandidate]
    message: str | None = None  # NVD could not be asked


ReadStatus = Literal["ok", "failed", "not_mapped"]


class ProductReadResult(StrictModel):
    product_id: str
    display_name: str
    cpe: str | None = None
    status: ReadStatus
    message: str | None = None
    kept_count: int = 0
    not_yet_scored: int = 0
    read_count: int = Field(default=0, description="CVEs NVD returned for the CPE.")


class VulnerabilityRun(StrictModel):
    run_id: str
    started_at: datetime
    finished_at: datetime | None = None
    created_by: str
    status: Literal["running", "done", "stopped"]
    product_ids: list[str] | None = Field(
        default=None, description="The products a refresh of selected products covered."
    )
    total: int = Field(description="Products to read (mapped products in the run's scope).")
    done: int = 0
    current: str | None = Field(default=None, description="The product being read now.")
    results: list[ProductReadResult] = Field(default_factory=list[ProductReadResult])
    failed_count: int = 0
    note: str | None = Field(
        default=None, description="A run-wide note, such as EPSS being unavailable."
    )


class VulnerabilityRefreshRequest(StrictModel):
    product_ids: list[str] | None = Field(default=None, min_length=1)


class VulnerabilityRow(StrictModel):
    product_id: str
    display_name: str
    cpe: str
    operating_system: bool = False
    services: list[str] = Field(description="Services that run it, by name.")
    platforms: list[str] = Field(description="Platforms that run it, by name.")
    advisory_count: int
    exploited_count: int
    critical_count: int
    highest_score: float | None = None
    highest_severity: Severity | None = None
    newest: date | None = None
    read_at: datetime | None = Field(default=None, description="The last clean NVD read.")
    failed: str | None = Field(
        default=None, description="The last attempt failed with this message."
    )
    not_yet_scored: int = Field(
        default=0, description="CVEs in the window with no CVSS v3/v4 score, not in KEV."
    )
    installation_count: int = Field(default=0, description="Places the product runs.")
    in_range_installations: int = Field(
        default=0, description="D-90: installations in NVD's range of a shown CVE."
    )
    outside_count: int = Field(
        default=0, description="D-90: kept CVEs outside NVD's range on every installation."
    )
    kev_outside: list[str] = Field(
        default_factory=list[str],
        description="D-90 §6: KEV CVEs outside the range on every installation.",
    )
    cves: list[ShownCve] = Field(description="The CVEs shown, in order.")
    left_out_of_service: bool = Field(
        default=False,
        description="D-95: under a `service:` filter, an OS Summary and Where to focus leave "
        "out of the service's counts.",
    )


class NotCheckedRow(StrictModel):
    product_id: str
    display_name: str
    operating_system: bool = False
    services: list[str]
    platforms: list[str]


WhereKind = Literal["service", "platform", "hosts"]


class WhereFilter(StrictModel):
    """D-91 §5: the page narrowed to one service, one platform or a service's hosts."""

    value: str = Field(description='As in the URL: "service:irrd", "hosts:irrd".')
    kind: WhereKind
    record_id: str
    label: str = Field(description='The chip: "Service: IRRd", "Hosts of IRRd".')


CveCountStatus = Literal["counted", "not_read", "not_checked", "no_software"]


class FailedRead(StrictModel):
    """D-92 §2: a product whose last NVD read failed; its CVEs are kept from `kept_from`."""

    display_name: str
    message: str | None = None
    kept_from: datetime | None = Field(default=None, description="The read kept; None: never.")


class OsLeftOut(StrictModel):
    """D-95: an operating system a service's counts leave out (a container build's distro),
    with the counts it would have added."""

    product_id: str
    name: str = Field(description="The product and its versions there (`Debian 12`).")
    place: Literal["image", "instance", "both"] = Field(
        description="A content of a container image, installed on an instance, or both."
    )
    read: bool = Field(description="Its CPE has a current read.")
    in_range: int = 0
    exploited: int = 0


class CveCounts(StrictModel):
    """D-91 §3, §6: the kept CVEs In NVD's range on one record's own installations (or a
    service's hosts'), each CVE once, computed when read. Can't tell is never counted in
    `in_range`; Outside NVD's range never counts."""

    where: str = Field(description="The Vulnerabilities page's filter for these counts.")
    status: CveCountStatus = Field(
        description="counted; not_read (mapped, never read); not_checked (no product mapped); "
        "no_software (nothing in scope runs there)."
    )
    in_range: int = 0
    exploited: int = Field(default=0, description="Of those, in CISA KEV.")
    exploited_ids: list[str] = Field(default_factory=list[str])
    cant_tell: int = Field(default=0, description="CVEs Can't tell and never In range here.")
    cant_tell_ids: list[str] = Field(default_factory=list[str])
    not_checked: int = Field(default=0, description="Products here with no CPE set.")
    not_checked_names: list[str] = Field(default_factory=list[str])
    not_read: int = Field(default=0, description="Mapped products here not read yet.")
    read_at: datetime | None = Field(default=None, description="The latest read counted.")
    failed: list[FailedRead] = Field(
        default_factory=list[FailedRead],
        description="D-92 §2: products here whose last read failed (their older read is kept).",
    )
    os_left_out: list[OsLeftOut] = Field(
        default_factory=list[OsLeftOut],
        description="D-95: a service's operating systems, not counted here.",
    )
    os_left_out_note: str | None = Field(
        default=None,
        description="D-95: the hover's sentence (`Not counted: Debian 12, the OS of a "
        "container image (24 in range, 17 exploited).`).",
    )


class VulnerabilitiesView(StrictModel):
    rows: list[VulnerabilityRow]
    not_checked: list[NotCheckedRow]
    run: VulnerabilityRun | None = None
    window_months: int
    floor: Severity
    in_scope: int = Field(description="Software products something runs.")
    mapped_count: int = Field(description="Products with a CPE (rows before filters).")
    exploited_rows: int = Field(description="Rows with a KEV CVE, before the chips.")
    critical_rows: int = Field(description="Rows with a Critical CVE, before the chips.")
    q: str | None = None
    exploited: bool = False
    critical: bool = False
    outside: bool = Field(default=False, description="D-90: Show outside range is on.")
    outside_cves: int = Field(
        default=0, description="CVEs outside NVD's range on the rows searched (the chip's count)."
    )
    where: WhereFilter | None = Field(default=None, description="D-91 §5: the record filter.")
    left_out_note: str | None = Field(
        default=None,
        description="D-95: under a `service:` filter, the OS rows Summary and Where to focus "
        "leave out of the service's counts, in a sentence.",
    )
