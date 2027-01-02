from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PlatformModel(StrEnum):
    LAYERED = "layered"
    INTEGRATED = "integrated"


class PlatformCategory(StrEnum):
    PHYSICAL = "physical"
    VM = "vm"
    CLUSTER = "cluster"
    MANAGED = "managed"
    APPLIANCE = "appliance"
    # D-73: where tool images run (a workstation, a CI runner); never flagged for a missing
    # OS or orchestration layer.
    LOCAL_HOST = "local_host"
    OTHER = "other"


class PackageType(StrEnum):
    SOFTWARE = "software"
    HELM_CHART = "helm-chart"
    IMAGE = "image"  # D-65: a base image repository; its contents carry the evidence


class ImageSource(StrEnum):
    """D-73: a container image product is pulled from a registry or built by the team."""

    EXTERNAL = "external"  # pulled from Docker Hub, Quay and the like; TPS checks upstream
    CUSTOM = "custom"  # built and managed by the team; the team records its builds


class BaseImageRole(StrEnum):
    """D-65: a base image reference's stage in a multi-stage build."""

    FINAL = "final"
    BUILD = "build"


class LineDecisionStep(StrEnum):
    """Which step of the automatic update check decided the installed line (D-39)."""

    LIFECYCLE = "lifecycle"
    LINE_HISTORY = "line_history"
    PRODUCT_PATTERN = "product_pattern"
    THIN_HISTORY = "thin_history"
    NEWEST_LINE = "newest_line"


class VersionProvenance(StrEnum):
    MANUAL = "manual"
    CHART_DEFAULT = "chart-default"
    HELM_VALUES = "helm-values"
    HELM_MANIFEST = "helm-manifest"
    IMAGE_TAG = "image-tag"  # D-70: read from a known base image's tag, ticked by the user
    # D-84: read from an image's build steps (`ARG BIND9_VERSION=9.18.50`), ticked by the user
    IMAGE_CONFIG = "image-config"


class EvidenceValidity(StrEnum):
    VALID = "valid"
    STALE_CHART_CONTEXT = "stale-chart-context"
    UNVERIFIED = "unverified"


class LifecycleStatus(StrEnum):
    """Upstream support state and phase (D-5). Separate from the support-ends band."""

    SUPPORTED = "supported"
    MAINTENANCE = "maintenance"
    EXTENDED = "extended"
    EOL = "eol"
    UNKNOWN = "unknown"


class SupportEndsBand(StrEnum):
    """Runway to the support-end date, dates only (D-5)."""

    RED = "red"
    AMBER = "amber"
    GREEN = "green"
    GRAY = "gray"
    # D-79: the evidence says the line is supported and names no end date (endoflife.date
    # `eol: false`). Not Unknown: TPS has evidence; not Green: no runway is known.
    OPEN = "open"


class MatrixBand(StrEnum):
    """A Risk by criticality cell's band on the risk matrix (D-98): its criticality against
    its support-ends band, low to extreme. Shading only: never a score, a rule or an order."""

    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    EXTREME = "extreme"


class CurrencyBand(StrEnum):
    """Version currency (D-7). Never red; never combined with the support-ends band."""

    AMBER = "amber"
    GREEN = "green"
    GRAY = "gray"


class ImageUpdate(StrEnum):
    """D-72: a newer version of a product inside an image comes with the image. Set only on
    a content with a confirmed newer version; it then counts through the image, never itself."""

    UPGRADE_IMAGE = "upgrade_image"  # the image has a newer tag
    NO_NEWER_TAG = "no_newer_tag"  # tags were checked; none is newer
    TAGS_NOT_CHECKED = "tags_not_checked"  # the image counts once, unconfirmed


class ReleaseLineTier(StrEnum):
    """Release line activity without lifecycle evidence (D-36). A fact, never a band."""

    QUIET = "quiet"
    LIKELY_UNSUPPORTED = "likely_unsupported"


class SupportEndRule(StrEnum):
    """Which rule set an installation's support-end date (D-16 tooltip)."""

    VENDOR = "vendor"
    N_MINUS_2 = "n-minus-2"


# --- Assessment scales (O-4, D-8). Each starts at "not_assessed". ---


class BusinessCriticality(StrEnum):
    NOT_ASSESSED = "not_assessed"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


class ObservabilityCoverage(StrEnum):
    NOT_ASSESSED = "not_assessed"
    NONE = "none"
    BASIC = "basic"
    OPERATIONAL = "operational"
    COMPREHENSIVE = "comprehensive"


class DocumentationCoverage(StrEnum):
    NOT_ASSESSED = "not_assessed"
    NONE = "none"
    BASIC = "basic"
    OPERATIONAL = "operational"
    COMPLETE_AND_CURRENT = "complete_and_current"


class StaffProficiency(StrEnum):
    """Team-level rating per service or platform. Individuals are never rated."""

    NOT_ASSESSED = "not_assessed"
    NONE = "none"
    LEARNING = "learning"
    PROFICIENT = "proficient"
    EXPERT = "expert"


class SinglePointOfFailure(StrEnum):
    NOT_ASSESSED = "not_assessed"
    NO = "no"
    YES = "yes"


class CustomerFacing(StrEnum):
    """D-53: whether a service is used directly by customers (Summary's Customer-facing
    exposure). A service field, not an assessment dimension."""

    NOT_ASSESSED = "not_assessed"
    NO = "no"
    YES = "yes"


class JiraWorkType(StrEnum):
    FEATURE = "feature"
    MAINTENANCE = "maintenance"
    UNPLANNED = "unplanned"


class WorkFilter(StrEnum):
    """Completed-work filter (SPEC §4), including the combined maintenance + unplanned."""

    ALL = "all"
    FEATURE = "feature"
    MAINTENANCE = "maintenance"
    UNPLANNED = "unplanned"
    MAINTENANCE_UNPLANNED = "maintenance_unplanned"


class SummaryStatus(StrEnum):
    """Summary card and list status filter (D-30): support-ends band or update. Green
    (Supported) has no card; it is a filter only, for Summary's Risk by criticality (D-53)."""

    RED = "red"
    AMBER = "amber"
    UPDATE = "update"
    GRAY = "gray"
    GREEN = "green"
    OPEN = "open"  # D-79: No end yet, a filter only (Risk by criticality's column)


class UpdateLine(StrEnum):
    """D-80: the list pages' Updates filter; `status=update` stays all updates."""

    SAME_LINE = "same_line"  # a newer release in the installed release line
    NEWER_LINE = "newer_line"  # a newer release line than the installed one


class EvidenceProvider(StrEnum):
    """Evidence sources (SPEC §6). A catalog source reference is `provider[:key]`."""

    ENDOFLIFE = "endoflife"
    RGS = "rgs"
    MANUAL = "manual"
    K3S_CHANNELS = "k3s-channels"
    RKE2_CHANNELS = "rke2-channels"
    GITHUB = "github"
    GITLAB = "gitlab"
    HELM = "helm"
    ARTIFACTHUB = "artifacthub"
    ANITYA = "anitya"
    KUBERNETES_FALLBACK = "kubernetes-fallback"
    # D-72: image tags, fetched for image products (never a catalog source).
    DOCKERHUB = "dockerhub"
    QUAY = "quay"
    REGISTRY = "registry"  # M51b: the standard registry API, for any other public registry


class FindingCode(StrEnum):
    """Findings (support ended, EOL, ends soon, Extended), most severe first."""

    SUPPORT_ENDED = "support_ended"
    EOL = "eol"
    SUPPORT_ENDS_SOON = "support_ends_soon"
    EXTENDED = "extended"


class FocusRule(StrEnum):
    """ "Where to focus" rules (D-28), in priority order."""

    CRITICAL_LIFECYCLE = "critical_lifecycle"
    LIKELY_UNSUPPORTED = "likely_unsupported"
    CRITICAL_OBSERVABILITY = "critical_observability"
    UPGRADE_WORK = "upgrade_work"  # D-56: below High, software past end, ending or quiet


class FocusRuleChip(StrEnum):
    """Where to focus's rule chips (D-61): the same values as `FocusRule`, short words."""

    CRITICAL_LIFECYCLE = "critical_lifecycle"
    LIKELY_UNSUPPORTED = "likely_unsupported"
    CRITICAL_OBSERVABILITY = "critical_observability"
    UPGRADE_WORK = "upgrade_work"


class FocusFactCode(StrEnum):
    """The kinds of fact a "Where to focus" suggestion cites."""

    BUSINESS_CRITICALITY = "business_criticality"
    OBSERVABILITY_COVERAGE = "observability_coverage"
    RELEASE_LINE = "release_line"


class UpgradeBand(StrEnum):
    """The Upgrades due filter's bands (D-53, D-54), in urgency order: the existing bands,
    nothing new ranked."""

    PAST_END = "past_end"  # Support-ends band Red, or the EOL phase
    ENDS_SOON = "ends_soon"  # Amber: within 6 calendar months
    LIKELY_UNSUPPORTED = "likely_unsupported"  # D-36, no lifecycle evidence
    UPDATE = "update"  # a confirmed newer release (D-39): the Software page's filter only


# Display labels: the backend owns them so the frontend never hard-codes wording.
# Keyed by enum class: StrEnum members hash as their value, so a flat dict would
# collide (e.g. ObservabilityCoverage.BASIC vs DocumentationCoverage.BASIC).
LABELS: dict[type[StrEnum], dict[str, str]] = {
    LifecycleStatus: {
        "supported": "Supported",
        "maintenance": "Maintenance",
        "extended": "Extended",
        "eol": "EOL",
        "unknown": "Unknown",
    },
    SupportEndsBand: {
        "red": "EOL",
        "amber": "Ends soon",
        "green": "Supported",
        "gray": "Unknown",
        "open": "No end yet",
    },
    CurrencyBand: {"amber": "Update available", "green": "Current", "gray": "Unknown"},
    ReleaseLineTier: {"quiet": "Quiet line", "likely_unsupported": "Likely unsupported"},
    SupportEndRule: {"vendor": "Vendor date", "n-minus-2": "N−2 rule"},
    BusinessCriticality: {
        "not_assessed": "Not assessed",
        "low": "Low",
        "moderate": "Moderate",
        "high": "High",
        "critical": "Critical",
    },
    ObservabilityCoverage: {
        "not_assessed": "Not assessed",
        "none": "None",
        "basic": "Basic (up/down)",
        "operational": "Operational (metrics + alerts)",
        "comprehensive": "Comprehensive",
    },
    DocumentationCoverage: {
        "not_assessed": "Not assessed",
        "none": "None",
        "basic": "Basic",
        "operational": "Operational",
        "complete_and_current": "Complete and current",
    },
    StaffProficiency: {
        "not_assessed": "Not assessed",
        "none": "None",
        "learning": "Learning",
        "proficient": "Proficient",
        "expert": "Expert",
    },
    SinglePointOfFailure: {"not_assessed": "Not assessed", "no": "No", "yes": "Yes"},
    CustomerFacing: {"not_assessed": "Not assessed", "no": "No", "yes": "Yes"},
    JiraWorkType: {"feature": "Feature", "maintenance": "Maintenance", "unplanned": "Unplanned"},
    SummaryStatus: {
        "red": "EOL",
        "amber": "Ends soon",
        "update": "Updates available",
        "gray": "Unknown",
        "green": "Supported",
        "open": "No end yet",
    },
    WorkFilter: {
        "all": "All work",
        "feature": "Feature",
        "maintenance": "Maintenance",
        "unplanned": "Unplanned",
        "maintenance_unplanned": "Maintenance + unplanned",
    },
    EvidenceProvider: {
        "endoflife": "endoflife.date",
        "rgs": "Rancher Government",
        "manual": "Manual",
        "k3s-channels": "K3s release channels",
        "rke2-channels": "RKE2 release channels",
        "github": "GitHub releases",
        "gitlab": "GitLab releases",
        "helm": "Helm repository index",
        "artifacthub": "Artifact Hub",
        "anitya": "release-monitoring.org",
        "kubernetes-fallback": "Kubernetes upstream (fallback)",
        "dockerhub": "Docker Hub",
        "quay": "Quay",
        "registry": "Registry API",
    },
    VersionProvenance: {
        "manual": "Manual",
        "chart-default": "Chart default",
        "helm-values": "Imported values",
        "helm-manifest": "Imported manifest",
        "image-tag": "Image tag",
        "image-config": "Image build steps",
    },
    EvidenceValidity: {
        "valid": "Current chart context",
        "stale-chart-context": "Stale chart context",
        "unverified": "Unverified",
    },
    PlatformCategory: {
        "physical": "Physical",
        "vm": "VM",
        "cluster": "Cluster",
        "managed": "Managed service",
        "appliance": "Appliance",
        "local_host": "Local host",
        "other": "Other",
    },
    PlatformModel: {"layered": "Layered (OS + software)", "integrated": "Integrated suite"},
    PackageType: {"software": "Software", "helm-chart": "Helm chart", "image": "Container image"},
    BaseImageRole: {"final": "Final stage", "build": "Build stage"},
    ImageSource: {"external": "External", "custom": "Custom"},
    LineDecisionStep: {
        "lifecycle": "Lifecycle evidence",
        "line_history": "The line's own history",
        "product_pattern": "The product's pattern",
        "thin_history": "Too little dated history",
        "newest_line": "Newest line",
    },
    FindingCode: {
        "support_ended": "Support ended",
        "eol": "EOL",
        "support_ends_soon": "Support ends within 6 months",
        "extended": "Extended support",
    },
    FocusRule: {
        "critical_lifecycle": "Critical with lifecycle risk",
        "likely_unsupported": "Support unknown, version likely unsupported",
        "critical_observability": "Critical with thin observability",
        "upgrade_work": "Other upgrade work",
    },
    FocusRuleChip: {
        "critical_lifecycle": "Lifecycle risk",
        "likely_unsupported": "Support unknown",
        "critical_observability": "Observability",
        "upgrade_work": "Other upgrade work",
    },
    FocusFactCode: {
        "business_criticality": "Business criticality",
        "observability_coverage": "Observability",
        "release_line": "Release line",
    },
    UpgradeBand: {
        "past_end": "Past support end or EOL",
        "ends_soon": "Support ends within 6 months",
        "likely_unsupported": "Likely unsupported",
        "update": "Other confirmed updates",
    },
}


def label(member: StrEnum) -> str:
    return LABELS[type(member)][member.value]


class AuditMeta(StrictModel):
    """Integer revision for the 409 check (D-4) plus audit fields."""

    revision: int = Field(ge=1)
    created_by: str
    created_at: datetime
    updated_by: str
    updated_at: datetime
