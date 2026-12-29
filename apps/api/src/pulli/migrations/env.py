from alembic import context
from sqlalchemy import create_engine

from pulli.store import Base

with create_engine(context.config.get_main_option("sqlalchemy.url") or "").connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.execute("select pg_advisory_xact_lock(7855654)")
        context.run_migrations()
