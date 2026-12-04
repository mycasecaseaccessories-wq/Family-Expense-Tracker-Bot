import asyncio
import unittest
from decimal import Decimal

from app.db import Budget
from app.services import set_budget


class BudgetValidationTests(unittest.TestCase):
    def test_budget_table_has_per_user_currency_period_unique_constraint(self):
        constraints = list(Budget.__table__.constraints)
        unique = [item for item in constraints if item.__class__.__name__ == "UniqueConstraint"]
        self.assertTrue(any(
            set(column.name for column in item.columns) == {"user_id", "currency", "period"}
            for item in unique
        ))

    def test_rejects_unsupported_currency(self):
        with self.assertRaises(ValueError):
            asyncio.run(set_budget(None, 1, "USD", "monthly", Decimal("100")))

    def test_rejects_unsupported_period(self):
        with self.assertRaises(ValueError):
            asyncio.run(set_budget(None, 1, "MMK", "weekly", Decimal("100")))

    def test_rejects_non_positive_limit(self):
        with self.assertRaises(ValueError):
            asyncio.run(set_budget(None, 1, "MMK", "monthly", Decimal("0")))


if __name__ == "__main__":
    unittest.main()
