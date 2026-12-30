from datetime import date, datetime

from sqlalchemy import BigInteger, func
from sqlalchemy.orm import Mapped, mapped_column

from pulli.store import Base


class ProbeRow(Base):
    __tablename__ = "probes"

    part: Mapped[str] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    asked: Mapped[int]
    held: Mapped[int]
    works: Mapped[bool]
    at: Mapped[datetime] = mapped_column(server_default=func.now())


class BackupRow(Base):
    __tablename__ = "backups"

    at: Mapped[datetime] = mapped_column(primary_key=True)
    name: Mapped[str]
    bytes: Mapped[int] = mapped_column(BigInteger)
    seconds: Mapped[int]
    rows: Mapped[int] = mapped_column(BigInteger)
