"""Jira tickets (stored individually, upserted by key; D-10), import history, settings."""

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tps.db.base import Base
from tps.db.models.inventory import AuditMixin


class JiraTicketRow(AuditMixin, Base):
    """`revision` counts the imports that changed this ticket."""

    __tablename__ = "jira_tickets"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)  # upper-case
    issue_type: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str | None] = mapped_column(String(200))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    components: Mapped[list[str]] = mapped_column(JSONB, default=list)
    assignee: Mapped[str | None] = mapped_column(String(300))
    implementors: Mapped[list[str]] = mapped_column(JSONB, default=list)
    work_type: Mapped[str | None] = mapped_column(String(40))
    drivers: Mapped[list[str]] = mapped_column(JSONB, default=list)


class JiraImportRow(Base):
    __tablename__ = "jira_imports"

    import_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_by: Mapped[str] = mapped_column(String(200))
    report: Mapped[dict[str, Any]] = mapped_column(JSONB)


class SettingRow(AuditMixin, Base):
    """A named setting edited through preview → save (e.g. `jira_drivers`)."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
