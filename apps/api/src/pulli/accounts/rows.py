from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column

from pulli.store import Base

ROLES = "role in ('owner', 'engineer', 'reviewer', 'viewer')"


class WorkspaceRow(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    webhook: Mapped[str | None]
    keep_days: Mapped[int | None]


class PersonRow(Base):
    __tablename__ = "people"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    github: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    login: Mapped[str]
    name: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    seen_at: Mapped[datetime | None]
    guest: Mapped[bool] = mapped_column(default=False)


class MemberRow(Base):
    __tablename__ = "members"
    __table_args__ = (Index("members_of_person", "person"),)

    workspace: Mapped[str] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    person: Mapped[int] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(CheckConstraint(ROLES))
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SessionRow(Base):
    __tablename__ = "sessions"
    __table_args__ = (Index("sessions_of_person", "person"),)

    digest: Mapped[str] = mapped_column(primary_key=True)
    person: Mapped[int] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"))
    workspace: Mapped[str | None] = mapped_column(ForeignKey("workspaces.id", ondelete="SET NULL"))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    used_at: Mapped[datetime] = mapped_column(server_default=func.now())


class QuotaRow(Base):
    __tablename__ = "quotas"

    day: Mapped[date] = mapped_column(primary_key=True)
    who: Mapped[str] = mapped_column(primary_key=True)
    used: Mapped[int]


class AuditRow(Base):
    __tablename__ = "audit"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    workspace: Mapped[str]
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    actor: Mapped[int | None]
    who: Mapped[str]
    action: Mapped[str]
    subject: Mapped[str]
    details: Mapped[dict[str, Any]]

    __table_args__ = (Index("audit_newest_first", "workspace", text("id desc")),)


class FeedbackRow(Base):
    __tablename__ = "feedback"
    __table_args__ = (Index("feedback_of_run", "run"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    run: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    said_by: Mapped[str]
    about: Mapped[str]
    words: Mapped[str]
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    settled_at: Mapped[datetime | None]
    settled_by: Mapped[str | None]
