import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("request", sa.Text, nullable=False),
        sa.Column("benchmark", sa.Text, nullable=False),
        sa.Column("parent", sa.Text),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("outcome", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
    )
    op.create_index("runs_newest_first", "runs", [sa.text("created_at desc")])
    op.create_table(
        "events",
        sa.Column("run", sa.Text, sa.ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("seq", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
    )
    op.create_table(
        "blobs",
        sa.Column("run", sa.Text, sa.ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("digest", sa.Text, primary_key=True),
        sa.Column("body", sa.LargeBinary, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
    )
    op.execute("""
        create function refuse_change() returns trigger language plpgsql as
        $$ begin raise exception 'the event log is append-only'; end $$
    """)
    op.execute(
        "create trigger events_never_change before update on events for each row execute function refuse_change()"
    )
    op.execute("""
        create function announce_event() returns trigger language plpgsql as
        $$ begin perform pg_notify('run_events', new.run); return null; end $$
    """)
    op.execute(
        "create trigger events_are_announced after insert on events for each row execute function announce_event()"
    )


def downgrade() -> None:
    op.drop_table("blobs")
    op.drop_table("events")
    op.drop_table("runs")
    op.execute("drop function refuse_change(), announce_event()")
