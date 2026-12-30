from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

NOW = sa.text("now()")


def _at(name: str, *, given: bool = False) -> sa.Column[datetime]:
    if given:
        return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)
    return sa.Column(name, sa.DateTime(timezone=True))


def upgrade() -> None:
    op.add_column("workspaces", sa.Column("webhook", sa.Text))
    op.add_column("workspaces", sa.Column("keep_days", sa.Integer))
    op.add_column("stacks", sa.Column("repository", sa.Text))
    op.add_column("stacks", sa.Column("folder", sa.Text))
    op.create_table(
        "repositories",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("workspace", sa.Text, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("secret", sa.Text, nullable=False),
        _at("added_at", given=True),
        _at("heard_at"),
    )
    op.create_index("one_name_per_workspace", "repositories", ["workspace", sa.text("lower(name)")], unique=True)
    op.create_table(
        "exceptions",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("stack", sa.Text, sa.ForeignKey("stacks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dot", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("resource", sa.Text, nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("owner", sa.Text, nullable=False),
        sa.Column("expires", sa.Date, nullable=False),
        sa.Column("asker", sa.Integer, nullable=False),
        sa.Column("asked_by", sa.Text, nullable=False),
        _at("asked_at", given=True),
        sa.Column("approved", sa.Boolean),
        sa.Column("decider", sa.Integer),
        sa.Column("decided_by", sa.Text),
        _at("decided_at"),
        sa.Column("answer", sa.Text),
        _at("ended_at"),
        sa.Column("ended_by", sa.Text),
        sa.CheckConstraint("approved is not true or decider <> asker", name="nobody_approves_their_own"),
        sa.CheckConstraint("(approved is null) = (decider is null)", name="a_decision_has_a_decider"),
    )
    op.create_index(
        "one_exception_per_dot",
        "exceptions",
        ["stack", "dot"],
        unique=True,
        postgresql_where=sa.text("ended_at is null"),
    )
    op.create_table(
        "feedback",
        sa.Column("id", sa.Integer, sa.Identity(always=True), primary_key=True),
        sa.Column("run", sa.Text, sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("said_by", sa.Text, nullable=False),
        sa.Column("about", sa.Text, nullable=False),
        sa.Column("words", sa.Text, nullable=False),
        _at("at", given=True),
        _at("settled_at"),
        sa.Column("settled_by", sa.Text),
    )
    op.create_index("feedback_of_run", "feedback", ["run"])


def downgrade() -> None:
    for table in ("feedback", "exceptions", "repositories"):
        op.drop_table(table)
    for column in ("folder", "repository"):
        op.drop_column("stacks", column)
    for column in ("keep_days", "webhook"):
        op.drop_column("workspaces", column)
