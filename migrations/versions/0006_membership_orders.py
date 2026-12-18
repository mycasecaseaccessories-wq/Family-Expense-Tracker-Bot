"""Add Telegram Stars membership orders."""
from alembic import op
import sqlalchemy as sa

revision = "0006_membership_orders"
down_revision = "0005_membership_plan_catalog"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "membership_orders",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_code", sa.String(length=32), nullable=False),
        sa.Column("term", sa.String(length=16), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="XTR"),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("payload", sa.String(length=128), nullable=False, unique=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("telegram_payment_charge_id", sa.String(length=128), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_membership_orders_user_id", "membership_orders", ["user_id"])
    op.create_index("ix_membership_orders_payload", "membership_orders", ["payload"], unique=True)
    op.create_index("ix_membership_orders_status", "membership_orders", ["status"])


def downgrade():
    op.drop_index("ix_membership_orders_status", table_name="membership_orders")
    op.drop_index("ix_membership_orders_payload", table_name="membership_orders")
    op.drop_index("ix_membership_orders_user_id", table_name="membership_orders")
    op.drop_table("membership_orders")
