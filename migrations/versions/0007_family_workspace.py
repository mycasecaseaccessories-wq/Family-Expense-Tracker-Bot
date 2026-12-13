"""Add isolated family workspaces and shared transaction ledger."""
from alembic import op
import sqlalchemy as sa

revision = "0007_family_workspace"
down_revision = "0006_membership_orders"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "family_groups",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("owner_user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_family_groups_owner_user_id", "family_groups", ["owner_user_id"])

    op.create_table(
        "family_members",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("family_id", sa.Integer(), sa.ForeignKey("family_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(length=12), nullable=False, server_default="member"),
        sa.Column("status", sa.String(length=12), nullable=False, server_default="active"),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_family_member_user"),
        sa.UniqueConstraint("family_id", "user_id", name="uq_family_member_group_user"),
    )
    op.create_index("ix_family_members_family_id", "family_members", ["family_id"])
    op.create_index("ix_family_members_user_id", "family_members", ["user_id"])

    op.create_table(
        "family_invites",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("family_id", sa.Integer(), sa.ForeignKey("family_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("created_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_family_invites_family_id", "family_invites", ["family_id"])

    op.create_table(
        "family_transactions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("family_id", sa.Integer(), sa.ForeignKey("family_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_family_transactions_family_id", "family_transactions", ["family_id"])
    op.create_index("ix_family_transactions_created_by_user_id", "family_transactions", ["created_by_user_id"])
    op.create_index("ix_family_transactions_created_at", "family_transactions", ["created_at"])

    op.create_table(
        "family_budgets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("family_id", sa.Integer(), sa.ForeignKey("family_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("period", sa.String(length=8), nullable=False),
        sa.Column("limit_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("family_id", "currency", "period", name="uq_family_budget_currency_period"),
    )
    op.create_index("ix_family_budgets_family_id", "family_budgets", ["family_id"])
    op.execute(
        "UPDATE membership_plans SET description = 'Shared household budget and transaction workspace' WHERE code = 'family'"
    )


def downgrade():
    op.execute(
        "UPDATE membership_plans SET description = 'Shared family workspace (feature rollout pending)' WHERE code = 'family'"
    )
    op.drop_index("ix_family_budgets_family_id", table_name="family_budgets")
    op.drop_table("family_budgets")
    op.drop_index("ix_family_transactions_created_at", table_name="family_transactions")
    op.drop_index("ix_family_transactions_created_by_user_id", table_name="family_transactions")
    op.drop_index("ix_family_transactions_family_id", table_name="family_transactions")
    op.drop_table("family_transactions")
    op.drop_index("ix_family_invites_family_id", table_name="family_invites")
    op.drop_table("family_invites")
    op.drop_index("ix_family_members_user_id", table_name="family_members")
    op.drop_index("ix_family_members_family_id", table_name="family_members")
    op.drop_table("family_members")
    op.drop_index("ix_family_groups_owner_user_id", table_name="family_groups")
    op.drop_table("family_groups")
