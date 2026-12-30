import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    op.add_column("people", sa.Column("guest", sa.Boolean, nullable=False, server_default=sa.false()))
    op.create_table(
        "quotas",
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("who", sa.Text, primary_key=True),
        sa.Column("used", sa.Integer, nullable=False),
    )
    op.create_table(
        "spending",
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("dollars", sa.Double, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("spending")
    op.drop_table("quotas")
    op.drop_column("people", "guest")
