from datetime import date
from typing import Optional
from .common import (
    AssessmentLevel, AuditMeta, ComparisonScope, EvidenceValidity,
    PackageType, PlatformModel, StrictModel, VersionProvenance,
)


class Team(StrictModel):
    team_id: str
    display_name: str
    meta: AuditMeta


class SoftwareProduct(StrictModel):
    product_id: str
    display_name: str
    purpose: str
    package_type: PackageType = PackageType.SOFTWARE
    comparison_scope: ComparisonScope = ComparisonScope.SAME_LINE
    lifecycle_source: Optional[str] = None
    release_source: Optional[str] = None
    chart_repo_url: Optional[str] = None
    chart_name: Optional[str] = None
    candidate_product_ids: list[str] = Field(default_factory=list)
    meta: AuditMeta


class OperationalAssessment(StrictModel):
    business_criticality: AssessmentLevel = AssessmentLevel.UNKNOWN
    observability_coverage: AssessmentLevel = AssessmentLevel.UNKNOWN
    documentation_coverage: AssessmentLevel = AssessmentLevel.UNKNOWN
    staff_proficiency: AssessmentLevel = AssessmentLevel.UNKNOWN
    change_difficulty: AssessmentLevel = AssessmentLevel.UNKNOWN
    single_point_of_failure: Optional[bool] = None
    rationale: Optional[str] = None
    assessed_at: Optional[date] = None


class SoftwareInstallation(StrictModel):
    installation_id: str
    product_id: str
    recorded_version: Optional[str] = None
    provenance: VersionProvenance = VersionProvenance.MANUAL
    evidence_validity: EvidenceValidity = EvidenceValidity.UNVERIFIED
    owner_chart_installation_id: Optional[str] = None
    is_os_layer: bool = False
    local_notes: Optional[str] = None
    assessment: OperationalAssessment = Field(default_factory=OperationalAssessment)


class ChartInstallation(StrictModel):
    chart_installation_id: str
    product_id: str
    chart_version: str
    release_name: str
    namespace: str
    repo_url_override: Optional[str] = None


class Platform(StrictModel):
    platform_id: str
    display_name: str
    platform_model: PlatformModel
    team_id: str = "unassigned"
    jira_component: Optional[str] = None
    installations: list[SoftwareInstallation] = Field(default_factory=list)
    assessment: OperationalAssessment = Field(default_factory=OperationalAssessment)
    meta: AuditMeta


class ComponentProfile(StrictModel):
    profile_id: str
    display_name: str
    installations: list[SoftwareInstallation] = Field(default_factory=list)


class Deployment(StrictModel):
    deployment_id: str
    hosting_platform_id: str
    component_profile_id: str
    environments: list[str] = Field(default_factory=list)
    chart_installations: list[ChartInstallation] = Field(default_factory=list)


class Service(StrictModel):
    service_id: str
    display_name: str
    team_id: str = "unassigned"
    jira_component: Optional[str] = None
    component_profiles: list[ComponentProfile] = Field(default_factory=list)
    deployments: list[Deployment] = Field(default_factory=list)
    assessment: OperationalAssessment = Field(default_factory=OperationalAssessment)
    meta: AuditMeta
