"""Add feature tables without altering legacy data."""
from alembic import op
import app.extended_db
from app.db import Base
revision="0002_extended"
down_revision="0001_baseline"
branch_labels=None
depends_on=None
def upgrade():
 bind=op.get_bind()
 names={"wallets","wallet_transfers","recurring_schedules","debts","debt_payments","receipts","user_preferences","entitlements","plan_prices"}
 for table in Base.metadata.sorted_tables:
  if table.name in names: table.create(bind=bind,checkfirst=True)
def downgrade():
 # Keep customer data on downgrade.
 pass
