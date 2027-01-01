"""Risk acceptances (D-96): the decision, its covered findings and its history.

A covered finding names its record by kind and ID without a foreign key: removing the
record leaves the finding No longer needed in the acceptance, never deletes it.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tps.db.base import Base

from .inventory import ID, AuditMixin


class RiskAcceptanceRow(AuditMixin, Base):
    __tablename__ = "risk_acceptances"

    acceptance_id: Mapped[str] = mapped_column(ID, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(Text)
    accepted_until: Mapped[date] = mapped_column(Date)

    findings: Mapped[list[RiskAcceptanceFindingRow]] = relationship(
        back_populates="acceptance",
        cascade="all, delete-orphan",
        order_by="RiskAcceptanceFindingRow.position",
    )
    history: Mapped[list[RiskAcceptanceHistoryRow]] = relationship(
        back_populates="acceptance",
        cascade="all, delete-orphan",
        order_by="RiskAcceptanceHistoryRow.revision",
    )


class RiskAcceptanceFindingRow(Base):
    """One covered finding: record (kind, ID), finding type and the product's release line."""

    __tablename__ = "risk_acceptance_findings"
    __table_args__ = (
        UniqueConstraint(
            "acceptance_id",
            "record_kind",
            "record_id",
            "finding_type",
            "product_id",
            "line",
            name="uq_risk_acceptance_finding",
        ),
    )

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    acceptance_id: Mapped[str] = mapped_column(
        ForeignKey("risk_acceptances.acceptance_id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    record_kind: Mapped[str] = mapped_column(String(20))
    record_id: Mapped[str] = mapped_column(ID, index=True)
    finding_type: Mapped[str] = mapped_column(String(40))
    product_id: Mapped[str] = mapped_column(ID)
    line: Mapped[str] = mapped_column(String(200), default="")
    # What it read when ticked (a finding code or `likely_unsupported`) and its names then.
    accepted_as: Mapped[str] = mapped_column(String(40))
    record_name: Mapped[str] = mapped_column(String(200))
    label: Mapped[str] = mapped_column(String(400))

    acceptance: Mapped[RiskAcceptanceRow] = relationship(back_populates="findings")


class RiskAcceptanceHistoryRow(Base):
    """An earlier version, kept by the save that replaced it: end date, reason, findings
    (`StoredFinding` values), who saved it and when."""

    __tablename__ = "risk_acceptance_history"
    __table_args__ = (
        UniqueConstraint("acceptance_id", "revision", name="uq_risk_acceptance_history"),
    )

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    acceptance_id: Mapped[str] = mapped_column(
        ForeignKey("risk_acceptances.acceptance_id", ondelete="CASCADE"), index=True
    )
    revision: Mapped[int] = mapped_column(Integer)
    accepted_until: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    findings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    saved_by: Mapped[str] = mapped_column(String(200))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    acceptance: Mapped[RiskAcceptanceRow] = relationship(back_populates="history")
