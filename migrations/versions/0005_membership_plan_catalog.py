"""Add configurable Free, Plus, Pro and Family membership plans."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_membership_plan_catalog"
down_revision = "0004_transaction_wallet"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "membership_plans",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(length=32), nullable=False, unique=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("features", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_membership_plans_code", "membership_plans", ["code"], unique=True)
    plans = sa.table(
        "membership_plans",
        sa.column("code", sa.String()),
        sa.column("name", sa.String()),
        sa.column("description", sa.String()),
        sa.column("features", postgresql.JSONB()),
        sa.column("active", sa.Boolean()),
        sa.column("sort_order", sa.Integer()),
    )
    op.bulk_insert(plans, [
        {"code": "free", "name": "Free", "description": "အခြေခံအသုံးပြုမှု", "features": {"history": True, "basic_reports": True}, "active": True, "sort_order": 0},
        {"code": "plus", "name": "Plus", "description": "Personal finance tools", "features": {"wallets": True, "debt": True, "recurring": True, "savings": True, "analytics": True, "excel_export": True, "receipts": True, "scheduled_reports": True}, "active": True, "sort_order": 1},
        {"code": "pro", "name": "Pro", "description": "Advanced finance tools", "features": {"wallets": True, "debt": True, "recurring": True, "savings": True, "analytics": True, "excel_export": True, "receipts": True, "scheduled_reports": True, "ai": True, "calendar": True, "backup": True}, "active": True, "sort_order": 2},
        {"code": "family", "name": "Family", "description": "Shared family workspace (feature rollout pending)", "features": {"wallets": True, "debt": True, "recurring": True, "savings": True, "analytics": True, "excel_export": True, "receipts": True, "scheduled_reports": True, "ai": True, "calendar": True, "backup": True, "family_sharing": True}, "active": True, "sort_order": 3},
    ])


def downgrade():
    op.drop_index("ix_membership_plans_code", table_name="membership_plans")
    op.drop_table("membership_plans")
