"""Create only the original application tables, preserving existing VPS data."""
from alembic import op
from app.db import Base

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

LEGACY_TABLES = (
    "users",
    "categories",
    "transactions",
    "budgets",
    "savings_goals",
)


def upgrade():
    # Keep the baseline limited to the original schema. Extended tables are
    # introduced by 0002_extended, rather than being silently created here.
    tables = [Base.metadata.tables[name] for name in LEGACY_TABLES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables, checkfirst=True)


def downgrade():
    # Baseline downgrade is intentionally non-destructive.
    pass
