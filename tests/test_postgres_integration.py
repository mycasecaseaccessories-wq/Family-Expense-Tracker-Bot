import os
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db import Base, Category, User
from app.services import (
    add_transaction,
    budget_progress,
    create_category,
    contribute_savings_goal,
    create_savings_goal,
    get_user_transactions,
    register_user,
    remove_category,
    search_transactions,
    set_budget,
)


DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "TEST_DATABASE_URL is not configured")
class PostgresIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine(DATABASE_URL)
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.session = self.sessions()

    async def asyncTearDown(self):
        await self.session.close()
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await self.engine.dispose()

    async def test_registration_creates_user_before_default_categories(self):
        await register_user(self.session, 900001, "Test User")
        user = await self.session.get(User, 900001)
        categories = await self.session.scalars(
            select(Category).where(Category.user_id == 900001)
        )
        self.assertIsNotNone(user)
        self.assertGreaterEqual(len(list(categories)), 1)

    async def test_transactions_are_isolated_by_telegram_user(self):
        await register_user(self.session, 900002, "User A")
        await register_user(self.session, 900003, "User B")
        await add_transaction(
            self.session, 900002, "expense", Decimal("120.00"),
            "MMK", "Food", "lunch",
        )
        own = await get_user_transactions(self.session, 900002)
        other = await get_user_transactions(self.session, 900003)
        self.assertEqual(len(own), 1)
        self.assertEqual(other, [])

    async def test_custom_categories_are_user_scoped(self):
        await register_user(self.session, 900007, "Category Owner")
        category, created = await create_category(
            self.session, 900007, "expense", "Books"
        )
        self.assertTrue(created)
        self.assertEqual(category.name, "Books")
        self.assertTrue(await remove_category(self.session, 900007, "expense", "Books"))
        self.assertFalse(await remove_category(self.session, 900008, "expense", "Books"))

    async def test_search_matches_category_and_note_only_for_owner(self):
        await register_user(self.session, 900009, "Search Owner")
        await register_user(self.session, 900010, "Other User")
        await add_transaction(
            self.session, 900009, "expense", Decimal("50.00"),
            "THB", "Transport", "taxi home",
        )
        await add_transaction(
            self.session, 900010, "expense", Decimal("70.00"),
            "THB", "Transport", "taxi",
        )
        matches = await search_transactions(self.session, 900009, "taxi")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].note, "taxi home")

    async def test_budget_progress_uses_only_owners_currency_and_period(self):
        await register_user(self.session, 900004, "Budget User")
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=1)
        end = now + timedelta(days=1)
        await set_budget(self.session, 900004, "MMK", "daily", Decimal("1000.00"))
        await add_transaction(
            self.session, 900004, "expense", Decimal("850.00"),
            "MMK", "Food", "",
        )
        result = await budget_progress(
            self.session, 900004, "MMK", "daily", start, end
        )
        self.assertEqual(result[0], Decimal("1000.00"))
        self.assertEqual(result[1], Decimal("850.00"))

    async def test_savings_goal_contribution_is_owner_scoped(self):
        await register_user(self.session, 900005, "Savings User")
        goal = await create_savings_goal(
            self.session, 900005, "Emergency Fund", "MMK", Decimal("5000.00")
        )
        updated = await contribute_savings_goal(
            self.session, 900005, goal.id, Decimal("750.00")
        )
        self.assertEqual(updated.saved_amount, Decimal("750.00"))
        denied = await contribute_savings_goal(
            self.session, 900006, goal.id, Decimal("100.00")
        )
        self.assertIsNone(denied)


if __name__ == "__main__":
    unittest.main()
