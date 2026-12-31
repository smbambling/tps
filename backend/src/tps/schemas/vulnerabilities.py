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
    cves: list[VulnerabilityRecord]


class NotCheckedRow(StrictModel):
    product_id: str
    display_name: str
    operating_system: bool = False
    services: list[str]
    platforms: list[str]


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
