from datetime import date
from typing import Annotated

from pydantic import BeforeValidator, Field

from .common import (
    AuditMeta,
    BusinessCriticality,
    CustomerFacing,
    DocumentationCoverage,
    EvidenceValidity,
    ImageSource,
    LifecycleStatus,
    ObservabilityCoverage,
    PackageType,
    PlatformCategory,
    PlatformModel,
    SinglePointOfFailure,
    StaffProficiency,
    StrictModel,
    VersionProvenance,
)

UNASSIGNED_TEAM_ID = "unassigned"


class TeamDraft(StrictModel):
    team_id: str
    display_name: str


class Team(TeamDraft):
    meta: AuditMeta


class ManualLifecycleEntry(StrictModel):
    """Manually recorded lifecycle evidence for one version line; wins over providers."""

    version_line: str = Field(min_length=1)
    phase: LifecycleStatus | None = None
    maintenance_from: date | None = None
    support_end_date: date | None = None
    source_url: str | None = None
    note: str | None = None


def clean_digest(value: object) -> object:
    """D-86: a digest as the hint commands print it is stored bare: `bind9@sha256:AB…`,
    `docker.io/…@sha256:…` or `docker-pullable://…@sha256:…` → `sha256:ab…`; blank → None."""
    if not isinstance(value, str):
        return value
    text = value.strip().rsplit("@", 1)[-1].strip().lower()
    return text or None


Digest = Annotated[str | None, BeforeValidator(clean_digest)]


class BuildRef(StrictModel):
    """D-73: a catalog build, by its image product and tag (`python-image`, `3.12.16-slim`).
    D-86: `digest` picks one copy of a tag recorded more than once (an overwritten tag such
    as bind9's `9.18`); with none, the copy listed first."""

    product_id: str = Field(min_length=1)
    tag: str = Field(min_length=1)
    digest: Digest = Field(default=None, exclude_if=lambda v: v is None)


class BuildSoftware(StrictModel):
    """D-73: a software product inside a build: an external build's contents or the software
    a custom build adds. `distro` marks an external build's base OS (one per build)."""

    product_id: str = Field(min_length=1)
    version: str | None = None
    distro: bool = False
    provenance: VersionProvenance = VersionProvenance.MANUAL


class BuildStage(StrictModel):
    """D-73: a builder image a custom build compiles in (`FROM golang:1.23 AS builder`)."""

    build: BuildRef
    stage_name: str | None = None


class ImageBuild(StrictModel):
    """D-73: one tag of a catalog image product. An external build records what it contains;
    a custom build its base build, the software the team adds and its build stages. Never a
    report record, never counted."""

    tag: str = Field(min_length=1)
    contents: list[BuildSoftware] = Field(default_factory=list[BuildSoftware])  # external
    base_build: BuildRef | None = None  # custom
    added_software: list[BuildSoftware] = Field(default_factory=list[BuildSoftware])  # custom
    build_stages: list[BuildStage] = Field(default_factory=list[BuildStage])  # custom
    build_date: date | None = None  # custom: orders a rebuild and tags with no version
    digest: Digest = None  # `sha256:…`


class ChartVersionImage(StrictModel):
    """D-76: an image a chart version deploys by default: its key in the chart (`prometheus`,
    `nginx`; unique within the version), a catalog image build (D-75: nothing else) and the
    packaged subchart it comes from, if any (shown as "from subchart X", never a record)."""

    name: str = Field(min_length=1)
    build: BuildRef
    subchart: str | None = None


class ChartVersion(StrictModel):
    """D-76: one version of a Helm chart product and the image builds it deploys by default,
    recorded once and shared by every service running it. Never a report record."""

    version: str = Field(min_length=1)
    images: list[ChartVersionImage] = Field(default_factory=list[ChartVersionImage])
    release_date: date | None = None  # custom charts: orders versions with no version number


class SoftwareProductDraft(StrictModel):
    """Catalog definition: identity and tracking defaults, never an installed version."""

    product_id: str
    display_name: str
    purpose: str
    package_type: PackageType = PackageType.SOFTWARE
    # D-39 removed the Update check. Accepted only so the preview can list a non-default
    # value an older client or file still sends as removed; never stored or returned.
    comparison_scope: str | None = Field(default=None, exclude=True)
    lifecycle_source: str | None = None  # `provider[:key]`, see domain/sources.py
    release_source: str | None = None
    extended_support_purchased: bool = False
    # D-36: old release lines stay maintained without regular releases (no line tiers).
    old_lines_maintained: bool = False
    # D-44 point 8: the project supports only its newest release line (lifecycle evidence
    # entered by hand); each line ends when the next line's first stable release ships.
    newest_line_only: bool = False
    newest_line_policy_url: str | None = None
    # D-53: a container orchestration product (OpenShift, Docker, K3s); the Support
    # roadmap groups platforms by it, as by their OS layer product.
    orchestration: bool = False
    # D-67: an operating system (RHEL, CentOS, Alpine, Debian): pickers offer it first for a
    # platform's Operating system and a base image's distro; the preview warns on a mismatch.
    operating_system: bool = False
    manual_lifecycle: list[ManualLifecycleEntry] = Field(default_factory=list)
    chart_repo_url: str | None = None
    chart_name: str | None = None
    # D-65: a container image product's repository, such as `docker.io/library/python`.
    image_repository: str | None = None
    # D-89: the NVD CPE vendor and product (`isc:bind`) its vulnerabilities are read for;
    # software only, set on the Sources tab.
    nvd_cpe: str | None = None
    # D-73: an image product is external (pulled) or custom (built by the team), and holds
    # its builds, one per tag. Other package types keep the default and no builds.
    # D-76: a Helm chart product is external (published) or custom too, and holds its
    # versions, each naming the image builds it deploys.
    image_source: ImageSource = ImageSource.EXTERNAL
    builds: list[ImageBuild] = Field(default_factory=list[ImageBuild])
    # D-84: an image product's build-step variable per content product, when the guess
    # (`<NAME>_VERSION` matched by name) is wrong or missing: content product ID → name.
    version_variables: dict[str, str] = Field(default_factory=dict[str, str])
    chart_versions: list[ChartVersion] = Field(default_factory=list[ChartVersion])
    candidate_product_ids: list[str] = Field(default_factory=list)


class SoftwareProduct(SoftwareProductDraft):
    meta: AuditMeta


class OperationalAssessment(StrictModel):
    business_criticality: BusinessCriticality = BusinessCriticality.NOT_ASSESSED
    observability_coverage: ObservabilityCoverage = ObservabilityCoverage.NOT_ASSESSED
    documentation_coverage: DocumentationCoverage = DocumentationCoverage.NOT_ASSESSED
    staff_proficiency: StaffProficiency = StaffProficiency.NOT_ASSESSED
    single_point_of_failure: SinglePointOfFailure = SinglePointOfFailure.NOT_ASSESSED
    notes: str | None = None
    assessed_at: date | None = None


class RuntimeDependency(StrictModel):
    """A runtime a component needs (e.g. a JRE under an application)."""

    dependency_id: str
    product_id: str
    recorded_version: str | None = None
    provenance: VersionProvenance = VersionProvenance.MANUAL
    recorded_lifecycle_phase: LifecycleStatus | None = None


class BaseImageRef(StrictModel):
    """D-73: the reference row of a build a service runs (`python:3.12.16-slim`), made only
    by build expansion (`domain/service_builds.py`), never stored or sent by a client. The
    installation's product is the image; its contents are installations owned by it
    (`owner_image_installation_id`)."""

    tag: str = Field(min_length=1)
    digest: Digest = None  # `sha256:…`
    # D-86: the image records this tag more than once; this row is the copy with `digest`.
    tag_repeated: bool = False


class SoftwareInstallation(StrictModel):
    installation_id: str
    product_id: str
    recorded_version: str | None = None
    provenance: VersionProvenance = VersionProvenance.MANUAL
    evidence_validity: EvidenceValidity = EvidenceValidity.UNVERIFIED
    owner_chart_installation_id: str | None = None
    # D-73: set only by build expansion (a build's reference row and the contents it owns);
    # never stored, never in API output. A draft carrying either is blocked.
    base_image: BaseImageRef | None = Field(default=None, exclude=True)
    owner_image_installation_id: str | None = Field(default=None, exclude=True)
    # Chart context (`repo|chart|version`) a derived version came from (domain/helm.py).
    chart_context: str | None = None
    is_os_layer: bool = False
    # Manually recorded phase; used only when upstream evidence has none.
    recorded_lifecycle_phase: LifecycleStatus | None = None
    runtime_dependencies: list[RuntimeDependency] = Field(default_factory=list)
    assessment: OperationalAssessment = Field(default_factory=OperationalAssessment)


class ChartImageOverride(StrictModel):
    """D-76: a service's own build of one image its chart version deploys (the chart's values
    overriding `image.tag`), a tag of that image; its provenance says where it came from."""

    tag: str = Field(min_length=1)
    provenance: VersionProvenance = VersionProvenance.MANUAL


class ChartInstallation(StrictModel):
    """D-76: a chart a software set runs: a catalog chart version, its release name and
    namespace, and its own builds (`image_builds`, image name in the chart → override); an
    image not named runs the version's default build."""

    chart_installation_id: str
    product_id: str
    chart_version: str
    release_name: str
    namespace: str
    repo_url_override: str | None = None
    image_builds: dict[str, ChartImageOverride] = Field(
        default_factory=dict[str, ChartImageOverride]
    )


class PlatformDraft(StrictModel):
    platform_id: str
    display_name: str
    category: PlatformCategory
    platform_model: PlatformModel
    team_id: str = UNASSIGNED_TEAM_ID
    jira_component: str | None = None
    installations: list[SoftwareInstallation] = Field(default_factory=list)
    assessment: OperationalAssessment = Field(default_factory=OperationalAssessment)


class Platform(PlatformDraft):
    meta: AuditMeta


class SetContainer(StrictModel):
    """D-74: a container a software set runs: its name (the Compose service's key, such as
    `irrd` or `postgres`) and its image's default build, a catalog build."""

    name: str = Field(min_length=1)
    image: BuildRef


class ComponentProfile(StrictModel):
    """A software set: the software and Helm charts its instances run (D-42), and (D-74)
    the containers they run, each a name and its image's default build."""

    profile_id: str
    display_name: str
    containers: list[SetContainer] = Field(default_factory=list[SetContainer])
    installations: list[SoftwareInstallation] = Field(default_factory=list)
    chart_installations: list[ChartInstallation] = Field(default_factory=list)


class ServiceInstance(StrictModel):
    """One installation of a service on a hosting platform (legacy: deployment)."""

    instance_id: str
    display_name: str
    hosting_platform_id: str
    component_profile_id: str
    # D-43: one value from the managed Environments list, or none.
    environment: str | None = None
    # D-74: its own builds, container name → a tag of that container's image, for the
    # containers that do not run the set's default build.
    container_builds: dict[str, str] = Field(default_factory=dict[str, str])


class ServiceDraft(StrictModel):
    service_id: str
    display_name: str
    team_id: str = UNASSIGNED_TEAM_ID
    jira_component: str | None = None
    # D-53: Summary's Customer-facing exposure lists the services marked Yes.
    customer_facing: CustomerFacing = CustomerFacing.NOT_ASSESSED
    component_profiles: list[ComponentProfile] = Field(default_factory=list)
    instances: list[ServiceInstance] = Field(default_factory=list)
    assessment: OperationalAssessment = Field(default_factory=OperationalAssessment)


class Service(ServiceDraft):
    meta: AuditMeta
