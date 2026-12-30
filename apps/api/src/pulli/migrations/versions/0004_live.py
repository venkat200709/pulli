from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

NOW = sa.text("now()")
ANNOUNCE = """
    create or replace function announce_event() returns trigger language plpgsql as
    $$ begin perform pg_notify('run_events', new.{column}); return null; end $$
"""


def _at(name: str, *, given: bool = False) -> sa.Column[datetime]:
    if given:
        return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)
    return sa.Column(name, sa.DateTime(timezone=True))


def upgrade() -> None:
    op.create_table(
        "logs",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("kind", sa.Text, nullable=False),
        _at("created_at", given=True),
    )
    op.execute("insert into logs (id, kind, created_at) select id, 'run', created_at from runs")
    op.create_foreign_key("runs_id_fkey", "runs", "logs", ["id"], ["id"], ondelete="CASCADE")
    for table in ("events", "blobs"):
        op.drop_constraint(f"{table}_run_fkey", table)
        op.alter_column(table, "run", new_column_name="log")
        op.create_foreign_key(f"{table}_log_fkey", table, "logs", ["log"], ["id"], ondelete="CASCADE")
    op.execute(ANNOUNCE.format(column="log"))

    op.create_table(
        "stacks",
        sa.Column("id", sa.Text, sa.ForeignKey("logs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("run", sa.Text, sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("benchmark", sa.Text, nullable=False),
        sa.Column("standing", JSONB, nullable=False),
        sa.Column("facts", JSONB, nullable=False),
        sa.Column("tools", JSONB, nullable=False),
        sa.Column("tried", JSONB, nullable=False),
        _at("tried_at"),
        _at("saved_at", given=True),
        _at("checked_at", given=True),
        _at("removed_at"),
    )
    op.create_index("one_stack_per_run", "stacks", ["run"], unique=True, postgresql_where=sa.text("removed_at is null"))
    op.create_table(
        "watches",
        sa.Column("id", sa.Text, sa.ForeignKey("logs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("stack", sa.Text, sa.ForeignKey("stacks.id", ondelete="CASCADE"), nullable=False),
        _at("started_at", given=True),
        _at("seen_at", given=True),
        _at("looked_at"),
        _at("ended_at"),
    )
    op.create_index(
        "one_watch_per_stack", "watches", ["stack"], unique=True, postgresql_where=sa.text("ended_at is null")
    )
    op.create_table(
        "sources",
        sa.Column("name", sa.Text, primary_key=True),
        sa.Column("marks", JSONB, nullable=False),
        sa.Column("trouble", sa.Text),
        sa.Column("failures", sa.Integer, nullable=False, server_default="0"),
        _at("checked_at"),
        _at("worked_at"),
        _at("next_at", given=True),
    )
    op.create_table(
        "signals",
        sa.Column("id", sa.Integer, sa.Identity(always=True), primary_key=True),
        sa.Column("source", sa.Text, sa.ForeignKey("sources.name", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("link", sa.Text, nullable=False),
        sa.Column("facts", JSONB, nullable=False),
        sa.Column("summary", sa.Text),
        sa.Column("summary_by", sa.Text),
        sa.Column("summary_tries", sa.Integer, nullable=False, server_default="0"),
        _at("published_at"),
        _at("found_at", given=True),
        sa.UniqueConstraint("source", "key"),
    )


def downgrade() -> None:
    for table in ("signals", "sources", "watches", "stacks"):
        op.drop_table(table)
    op.drop_constraint("runs_id_fkey", "runs")
    op.execute("delete from logs where kind <> 'run'")
    for table in ("events", "blobs"):
        op.drop_constraint(f"{table}_log_fkey", table)
        op.alter_column(table, "log", new_column_name="run")
        op.create_foreign_key(f"{table}_run_fkey", table, "runs", ["run"], ["id"], ondelete="CASCADE")
    op.execute(ANNOUNCE.format(column="run"))
    op.drop_table("logs")
