from datetime import date, datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PlatformModel(str, Enum):
    LAYERED = "layered"
    INTEGRATED = "integrated"


class PackageType(str, Enum):
    SOFTWARE = "software"
    HELM_CHART = "helm-chart"


class ComparisonScope(str, Enum):
    SAME_LINE = "same-line"
    LATEST_STABLE = "latest-stable"


class VersionProvenance(str, Enum):
    MANUAL = "manual"
    CHART_DEFAULT = "chart-default"
    HELM_VALUES = "helm-values"
    HELM_MANIFEST = "helm-manifest"


class EvidenceValidity(str, Enum):
    VALID = "valid"
    STALE_CHART_CONTEXT = "stale-chart-context"
    UNVERIFIED = "unverified"


class AssessmentLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


class RunwayBand(str, Enum):
    RED = "red"
    AMBER = "amber"
    GREEN = "green"
    GRAY = "gray"


class AuditMeta(StrictModel):
    revision: int = Field(ge=1)
    fingerprint: str
    created_by: str
    updated_by: str
    updated_at: datetime
