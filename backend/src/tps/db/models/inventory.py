"""Inventory tables. Roots carry `revision` + audit columns; value objects live in JSONB."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tps.db.base import Base

ID = String(200)


class AuditMixin:
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_by: Mapped[str] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TeamRow(AuditMixin, Base):
    __tablename__ = "teams"

    team_id: Mapped[str] = mapped_column(ID, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))


class SoftwareProductRow(AuditMixin, Base):
    __tablename__ = "software_products"

    product_id: Mapped[str] = mapped_column(ID, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))
    purpose: Mapped[str] = mapped_column(Text)
    package_type: Mapped[str] = mapped_column(String(40))
    lifecycle_source: Mapped[str | None] = mapped_column(String(200))
    release_source: Mapped[str | None] = mapped_column(String(200))
    extended_support_purchased: Mapped[bool] = mapped_column(default=False, server_default="false")
    old_lines_maintained: Mapped[bool] = mapped_column(default=False, server_default="false")
    newest_line_only: Mapped[bool] = mapped_column(default=False, server_default="false")
    newest_line_policy_url: Mapped[str | None] = mapped_column(Text)
    orchestration: Mapped[bool] = mapped_column(default=False, server_default="false")
    operating_system: Mapped[bool] = mapped_column(default=False, server_default="false")  # D-67
    manual_lifecycle: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    chart_repo_url: Mapped[str | None] = mapped_column(Text)
    chart_name: Mapped[str | None] = mapped_column(String(200))
    image_repository: Mapped[str | None] = mapped_column(Text)  # D-65
    nvd_cpe: Mapped[str | None] = mapped_column(String(200))  # D-89: vendor:product
    # D-73: external (pulled) or custom (built by the team); meaningful for images only.
    image_source: Mapped[str] = mapped_column(
        String(20), default="external", server_default="external"
    )
    candidate_product_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # D-76: a Helm chart product's versions, `[{version, images: [{name, build, subchart}],
    # release_date}]`; a value object read and written whole with the product.
    chart_versions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    # D-84: an image product's build-step variable per content product (`{bind9: BIND9_VERSION}`).
    version_variables: Mapped[dict[str, str]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )

    builds: Mapped[list[ImageBuildRow]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ImageBuildRow.position",
    )


class ImageBuildRow(Base):
    """D-73: one build (tag) of a catalog image product. References to other builds (the
    base build, build stages) are `{product_id, tag, digest?}` values checked by the preview.
    D-86: a tag may be recorded more than once, each copy with its own digest (deferred, so
    one save can add a copy and set the first copy's digest)."""

    __tablename__ = "image_builds"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "tag",
            "digest",
            name="uq_image_build_tag_digest",
            postgresql_nulls_not_distinct=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[str] = mapped_column(
        ForeignKey("software_products.product_id", ondelete="CASCADE"), index=True
    )
    tag: Mapped[str] = mapped_column(String(200))
    contents: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    base_build: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    added_software: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    build_stages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    build_date: Mapped[date | None] = mapped_column(Date)
    digest: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_by: Mapped[str] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    product: Mapped[SoftwareProductRow] = relationship(back_populates="builds")


class PlatformRow(AuditMixin, Base):
    __tablename__ = "platforms"

    platform_id: Mapped[str] = mapped_column(ID, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40))
    platform_model: Mapped[str] = mapped_column(String(40))
    team_id: Mapped[str | None] = mapped_column(
        ForeignKey("teams.team_id", ondelete="SET NULL"), index=True
    )
    jira_component: Mapped[str | None] = mapped_column(String(200))
    assessment: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    installations: Mapped[list[SoftwareInstallationRow]] = relationship(
        back_populates="platform",
        cascade="all, delete-orphan",
        order_by="SoftwareInstallationRow.position",
    )


class ServiceRow(AuditMixin, Base):
    __tablename__ = "services"

    service_id: Mapped[str] = mapped_column(ID, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))
    team_id: Mapped[str | None] = mapped_column(
        ForeignKey("teams.team_id", ondelete="SET NULL"), index=True
    )
    jira_component: Mapped[str | None] = mapped_column(String(200))
    customer_facing: Mapped[str] = mapped_column(
        String(20), default="not_assessed", server_default="not_assessed"
    )
    assessment: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    component_profiles: Mapped[list[ComponentProfileRow]] = relationship(
        back_populates="service",
        cascade="all, delete-orphan",
        order_by="ComponentProfileRow.position",
    )
    instances: Mapped[list[ServiceInstanceRow]] = relationship(
        back_populates="service",
        cascade="all, delete-orphan",
        order_by="ServiceInstanceRow.position",
    )


class ComponentProfileRow(Base):
    __tablename__ = "component_profiles"

    profile_id: Mapped[str] = mapped_column(ID, primary_key=True)
    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.service_id", ondelete="CASCADE"), index=True
    )
    display_name: Mapped[str] = mapped_column(String(200))
    # D-74: the containers the set runs: `[{name, image: {product_id, tag}}]`, each image's
    # default build.
    containers: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    position: Mapped[int] = mapped_column(Integer, default=0)

    service: Mapped[ServiceRow] = relationship(back_populates="component_profiles")
    installations: Mapped[list[SoftwareInstallationRow]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="SoftwareInstallationRow.position",
    )
    chart_installations: Mapped[list[ChartInstallationRow]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="ChartInstallationRow.position",
    )


class ServiceInstanceRow(Base):
    __tablename__ = "service_instances"

    instance_id: Mapped[str] = mapped_column(ID, primary_key=True)
    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.service_id", ondelete="CASCADE"), index=True
    )
    display_name: Mapped[str] = mapped_column(String(200))
    hosting_platform_id: Mapped[str] = mapped_column(
        ForeignKey("platforms.platform_id", ondelete="RESTRICT"), index=True
    )
    component_profile_id: Mapped[str] = mapped_column(
        # NO ACTION (checked at statement end) so a service delete can cascade both tables.
        ForeignKey("component_profiles.profile_id"),
        index=True,
    )
    # D-43: one environment per instance, a value from the managed list (or none).
    environment: Mapped[str | None] = mapped_column(String(100))
    # D-74: its own builds, container name → tag of that container's image; a container
    # not named runs the set's default build.
    container_builds: Mapped[dict[str, str]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    position: Mapped[int] = mapped_column(Integer, default=0)

    service: Mapped[ServiceRow] = relationship(back_populates="instances")
    # Unit-of-work order only: a save that removes a set and the instances on it updates or
    # deletes the instances before the set (the foreign key is checked per statement).
    component_profile: Mapped[ComponentProfileRow] = relationship()


class ChartInstallationRow(Base):
    __tablename__ = "chart_installations"

    chart_installation_id: Mapped[str] = mapped_column(ID, primary_key=True)
    # D-42: a chart belongs to the software set, like the software it installs.
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("component_profiles.profile_id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[str] = mapped_column(
        ForeignKey("software_products.product_id", ondelete="RESTRICT"), index=True
    )
    chart_version: Mapped[str] = mapped_column(String(100))
    release_name: Mapped[str] = mapped_column(String(200))
    namespace: Mapped[str] = mapped_column(String(200))
    repo_url_override: Mapped[str | None] = mapped_column(Text)
    # D-76: its own builds, image name in the chart → `{tag, provenance}`; an image not
    # named runs the chart version's default build.
    image_builds: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    position: Mapped[int] = mapped_column(Integer, default=0)

    profile: Mapped[ComponentProfileRow] = relationship(back_populates="chart_installations")


class SoftwareInstallationRow(Base):
    """Owned by exactly one platform or one component profile; ID unique per owner."""

    __tablename__ = "software_installations"
    __table_args__ = (
        CheckConstraint(
            "(platform_id IS NULL) <> (profile_id IS NULL)", name="installation_one_owner"
        ),
        UniqueConstraint("platform_id", "installation_id", name="uq_installation_platform"),
        UniqueConstraint("profile_id", "installation_id", name="uq_installation_profile"),
    )

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    installation_id: Mapped[str] = mapped_column(ID)
    platform_id: Mapped[str | None] = mapped_column(
        ForeignKey("platforms.platform_id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("component_profiles.profile_id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[str] = mapped_column(
        ForeignKey("software_products.product_id", ondelete="RESTRICT"), index=True
    )
    recorded_version: Mapped[str | None] = mapped_column(String(200))
    provenance: Mapped[str] = mapped_column(String(40))
    evidence_validity: Mapped[str] = mapped_column(String(40))
    owner_chart_installation_id: Mapped[str | None] = mapped_column(ID)
    chart_context: Mapped[str | None] = mapped_column(Text)
    is_os_layer: Mapped[bool] = mapped_column(default=False)
    recorded_lifecycle_phase: Mapped[str | None] = mapped_column(String(40))
    runtime_dependencies: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    assessment: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    position: Mapped[int] = mapped_column(Integer, default=0)

    platform: Mapped[PlatformRow | None] = relationship(back_populates="installations")
    profile: Mapped[ComponentProfileRow | None] = relationship(back_populates="installations")
