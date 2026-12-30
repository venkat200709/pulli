from alembic import context
from sqlalchemy import create_engine

from pulli.accounts import rows as accounts
from pulli.live import rows as live
from pulli.operations import rows as operations
from pulli.store import Base

assert accounts and live and operations


def ours(name: str | None, kind: str, _: object) -> bool:
    return kind != "table" or not (name or "").startswith("procrastinate")


with create_engine(context.config.get_main_option("sqlalchemy.url") or "").connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, include_name=ours)
    with context.begin_transaction():
        context.execute("select pg_advisory_xact_lock(7855654)")
        context.execute("set local lock_timeout = '5s'")
        context.run_migrations()
