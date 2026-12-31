"""D-89: kept CVEs per product, each product's last clean NVD read, and refresh runs."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tps.db.base import Base


class VulnerabilityRecordRow(Base):
    """One kept CVE of a product; `payload` is a VulnerabilityRecord (KEV and EPSS joined at
    refresh). A product's rows are replaced only when its NVD read succeeded."""

    __tablename__ = "vulnerability_records"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[str] = mapped_column(
        ForeignKey("software_products.product_id", ondelete="CASCADE"), index=True
    )
    cve_id: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VulnerabilityReadRow(Base):
    """A product's last clean NVD read: the CPE it was read for and what was not kept."""

    __tablename__ = "vulnerability_reads"

    product_id: Mapped[str] = mapped_column(
        ForeignKey("software_products.product_id", ondelete="CASCADE"), primary_key=True
    )
    cpe: Mapped[str] = mapped_column(String(200))
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    read_count: Mapped[int] = mapped_column(Integer, default=0)
    not_yet_scored: Mapped[int] = mapped_column(Integer, default=0)


class VulnerabilityRunRow(Base):
    """A Refresh vulnerabilities run; only the latest is kept. Updated after each product,
    so a page open during the run shows its progress."""

    __tablename__ = "vulnerability_runs"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Written after each product: a running run with an old heartbeat has stopped.
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20))  # running | done | stopped
    product_ids: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True, default=None)
    total: Mapped[int] = mapped_column(Integer, default=0)
    current: Mapped[str | None] = mapped_column(String(200), nullable=True)
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
