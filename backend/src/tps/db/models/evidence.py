"""Stored evidence (refreshed only on request, O-2) and the latest refresh run."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tps.db.base import Base


class EvidenceRecordRow(Base):
    """One normalized evidence item; `payload` is a LifecycleEvidence or ReleaseEvidence.

    Rows are replaced per (product, kind, source) only when that source fetched cleanly.
    """

    __tablename__ = "evidence_records"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[str] = mapped_column(
        ForeignKey("software_products.product_id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))  # lifecycle | release
    source: Mapped[str] = mapped_column(String(300))  # e.g. endoflife:rhel
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EvidenceRefreshRunRow(Base):
    __tablename__ = "evidence_refresh_runs"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(200))
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    # M71: the products a refresh of selected products covered; NULL for the whole catalog.
    product_ids: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True, default=None)
