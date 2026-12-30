from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

NOW = sa.text("now()")
ROLES = "role in ('owner', 'engineer', 'reviewer', 'viewer')"


def _at(name: str, *, given: bool = False) -> sa.Column[datetime]:
    if given:
        return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)
    return sa.Column(name, sa.DateTime(timezone=True))


def _in_workspace() -> sa.Column[str]:
    return sa.Column("workspace", sa.Text, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        _at("created_at", given=True),
    )
    op.create_table(
        "people",
        sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
        sa.Column("github", sa.BigInteger, unique=True),
        sa.Column("login", sa.Text, nullable=False),
        sa.Column("name", sa.Text),
        _at("created_at", given=True),
        _at("seen_at"),
    )
    op.create_table(
        "members",
        _in_workspace(),
        sa.Column("person", sa.Integer, sa.ForeignKey("people.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.Text, sa.CheckConstraint(ROLES), nullable=False),
        _at("added_at", given=True),
    )
    op.create_index("members_of_person", "members", ["person"])
    op.create_table(
        "sessions",
        sa.Column("digest", sa.Text, primary_key=True),
        sa.Column("person", sa.Integer, sa.ForeignKey("people.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace", sa.Text, sa.ForeignKey("workspaces.id", ondelete="SET NULL")),
        _at("started_at", given=True),
        _at("used_at", given=True),
    )
    op.create_index("sessions_of_person", "sessions", ["person"])
    op.create_table(
        "audit",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), primary_key=True),
        sa.Column("workspace", sa.Text, nullable=False),
        _at("at", given=True),
        sa.Column("actor", sa.Integer),
        sa.Column("who", sa.Text, nullable=False),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("subject", sa.Text, nullable=False),
        sa.Column("details", JSONB, nullable=False),
    )
    op.create_index("audit_newest_first", "audit", ["workspace", sa.text("id desc")])
    op.execute("""
        create function refuse_audit_change() returns trigger language plpgsql as
        $$ begin raise exception 'the audit log is append-only'; end $$
    """)
    op.execute("""
        create trigger audit_never_changes before update or delete or truncate on audit
        for each statement execute function refuse_audit_change()
    """)
    op.execute("insert into workspaces (id, name) values ('home', 'This Pulli')")
    op.execute("insert into people (login) values ('you')")
    op.execute("insert into members (workspace, person, role) select 'home', id, 'owner' from people")
    op.add_column("runs", sa.Column("workspace", sa.Text, nullable=False, server_default="home"))
    op.create_foreign_key("runs_workspace_fkey", "runs", "workspaces", ["workspace"], ["id"], ondelete="CASCADE")
    op.add_column("runs", sa.Column("made_by", sa.Integer))
    op.create_foreign_key("runs_made_by_fkey", "runs", "people", ["made_by"], ["id"], ondelete="SET NULL")
    op.create_index("runs_of_workspace", "runs", ["workspace", sa.text("created_at desc")])


def downgrade() -> None:
    op.drop_index("runs_of_workspace", "runs")
    op.drop_column("runs", "made_by")
    op.drop_column("runs", "workspace")
    for table in ("audit", "sessions", "members", "people", "workspaces"):
        op.drop_table(table)
    op.execute("drop function refuse_audit_change()")
