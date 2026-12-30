from alembic import context
from sqlalchemy import create_engine

from pulli.accounts.rows import Base


def ours(name: str | None, kind: str, _: object) -> bool:
    return kind != "table" or not (name or "").startswith("procrastinate")


with create_engine(context.config.get_main_option("sqlalchemy.url") or "").connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, include_name=ours)
    with context.begin_transaction():
        context.execute("select pg_advisory_xact_lock(7855654)")
        context.run_migrations()
