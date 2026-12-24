"""The current report snapshot. Only the latest successful build is kept."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tps.db.base import Base


class ReportSnapshotRow(Base):
    __tablename__ = "report_snapshots"

    snapshot_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    assessment_date: Mapped[date] = mapped_column(Date)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    build_warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    created_by: Mapped[str] = mapped_column(String(200))
