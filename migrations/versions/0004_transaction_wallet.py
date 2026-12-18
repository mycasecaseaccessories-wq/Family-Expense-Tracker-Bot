"""Associate transactions with a wallet for reconciled balances."""
from alembic import op
import sqlalchemy as sa

revision = "0004_transaction_wallet"
down_revision = "0003_monthly_report_dedupe"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("transactions")}
    if "wallet_id" not in columns:
        op.add_column("transactions", sa.Column("wallet_id", sa.Integer(), nullable=True))

    foreign_keys = {fk.get("name") for fk in sa.inspect(bind).get_foreign_keys("transactions")}
    if "fk_transactions_wallet_id_wallets" not in foreign_keys:
        op.create_foreign_key(
            "fk_transactions_wallet_id_wallets",
            "transactions",
            "wallets",
            ["wallet_id"],
            ["id"],
            ondelete="SET NULL",
        )

    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("transactions")}
    if "ix_transactions_wallet_id" not in indexes:
        op.create_index("ix_transactions_wallet_id", "transactions", ["wallet_id"])


def downgrade():
    # Keep wallet links and customer data intact on downgrade.
    pass
