from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Identity, Index, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from pulli.store import Base, of_log


class StackRow(Base):
    __tablename__ = "stacks"
    __table_args__ = (Index("one_stack_per_run", "run", unique=True, postgresql_where=text("removed_at is null")),)

    id: Mapped[str] = mapped_column(of_log(), primary_key=True)
    run: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    name: Mapped[str]
    benchmark: Mapped[str]
    standing: Mapped[dict[str, Any]]
    facts: Mapped[dict[str, Any]]
    tools: Mapped[dict[str, Any]]
    tried: Mapped[dict[str, Any]]
    tried_at: Mapped[datetime | None]
    saved_at: Mapped[datetime] = mapped_column(server_default=func.now())
    checked_at: Mapped[datetime] = mapped_column(server_default=func.now())
    removed_at: Mapped[datetime | None]


class WatchRow(Base):
    __tablename__ = "watches"
    __table_args__ = (Index("one_watch_per_stack", "stack", unique=True, postgresql_where=text("ended_at is null")),)

    id: Mapped[str] = mapped_column(of_log(), primary_key=True)
    stack: Mapped[str] = mapped_column(ForeignKey("stacks.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    looked_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]


class SourceRow(Base):
    __tablename__ = "sources"

    name: Mapped[str] = mapped_column(primary_key=True)
    marks: Mapped[dict[str, Any]]
    trouble: Mapped[str | None]
    failures: Mapped[int] = mapped_column(server_default="0")
    checked_at: Mapped[datetime | None]
    worked_at: Mapped[datetime | None]
    next_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SignalRow(Base):
    __tablename__ = "signals"
    __table_args__ = (UniqueConstraint("source", "key"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    source: Mapped[str] = mapped_column(ForeignKey("sources.name", ondelete="CASCADE"))
    key: Mapped[str]
    title: Mapped[str]
    link: Mapped[str]
    facts: Mapped[dict[str, Any]]
    summary: Mapped[str | None]
    summary_by: Mapped[str | None]
    summary_tries: Mapped[int] = mapped_column(server_default="0")
    published_at: Mapped[datetime | None]
    found_at: Mapped[datetime] = mapped_column(server_default=func.now())


__all__ = ["Base", "SignalRow", "SourceRow", "StackRow", "WatchRow"]
