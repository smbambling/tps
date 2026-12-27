"""Kept chart reads (D-44 point 9): what Discover read from one chart archive.

Keyed by repository + chart + version. Only the parsed chart tree and the archive digest
are kept; imported values and manifests are never stored, nor is the archive itself.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tps.db.base import Base


class ChartReadRow(Base):
    __tablename__ = "chart_reads"
    __table_args__ = (
        UniqueConstraint("repo_url", "chart_name", "chart_version", name="uq_chart_read"),
    )

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repo_url: Mapped[str] = mapped_column(Text)  # "" when the chart has no repository URL
    chart_name: Mapped[str] = mapped_column(String(200))
    chart_version: Mapped[str] = mapped_column(String(100))
    digest: Mapped[str] = mapped_column(String(100))  # sha256 of the archive
    origin: Mapped[str] = mapped_column(String(20))  # download | upload
    source: Mapped[str] = mapped_column(Text)  # archive URL or uploaded file name
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(200))
    updated_by: Mapped[str] = mapped_column(String(200))
    chart: Mapped[dict[str, Any]] = mapped_column(JSONB)  # DiscoveredChart, chart defaults
