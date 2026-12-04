"""Track the last monthly report delivered to each user."""
from alembic import op
import sqlalchemy as sa

revision = "0003_monthly_report_dedupe"
down_revision = "0002_extended"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "user_preferences",
        sa.Column("last_report_month", sa.String(length=7), nullable=True),
    )


def downgrade():
    op.drop_column("user_preferences", "last_report_month")
