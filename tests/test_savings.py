import asyncio
import unittest
from decimal import Decimal

from app.db import SavingsGoal
from app.services import create_savings_goal, contribute_savings_goal


class SavingsGoalTests(unittest.TestCase):
    def test_savings_goal_has_expected_money_fields(self):
        self.assertIn("target_amount", SavingsGoal.__table__.columns)
        self.assertIn("saved_amount", SavingsGoal.__table__.columns)
        self.assertIn("user_id", SavingsGoal.__table__.columns)

    def test_rejects_invalid_currency(self):
        with self.assertRaises(ValueError):
            asyncio.run(create_savings_goal(None, 1, "Emergency", "USD", Decimal("100")))

    def test_rejects_empty_title(self):
        with self.assertRaises(ValueError):
            asyncio.run(create_savings_goal(None, 1, " ", "MMK", Decimal("100")))

    def test_rejects_non_positive_target(self):
        with self.assertRaises(ValueError):
            asyncio.run(create_savings_goal(None, 1, "Emergency", "MMK", Decimal("0")))

    def test_rejects_non_positive_contribution(self):
        with self.assertRaises(ValueError):
            asyncio.run(contribute_savings_goal(None, 1, 1, Decimal("0")))


if __name__ == "__main__":
    unittest.main()
