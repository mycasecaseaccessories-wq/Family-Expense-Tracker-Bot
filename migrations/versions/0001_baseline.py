"""Create legacy tables if absent, preserving existing VPS tables."""
from alembic import op
from app.db import Base
revision="0001_baseline"
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
 Base.metadata.create_all(bind=op.get_bind(),checkfirst=True)
def downgrade():
 # Baseline downgrade is intentionally non-destructive.
 pass
