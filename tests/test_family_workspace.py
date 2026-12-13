import os
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db import Base
from app.extended_db import Entitlement
from app.family_service import (
    add_family_transaction,
    create_family,
    create_invite,
    get_family_transactions,
    get_family_budgets,
    get_family_budget_spend,
    set_family_budget,
    join_family,
    leave_family,
    remove_family_member,
)
from app.services import register_user

# Import all mapped models before create_all.
import app.extended_db
import app.family_db


DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@unittest.skipUnless(DATABASE_URL, "TEST_DATABASE_URL is not configured")
class FamilyWorkspaceIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine(DATABASE_URL)
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
            await connection.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.session = self.sessions()
        self.owner_id = 910001
        self.member_id = 910002
        await register_user(self.session, self.owner_id, "Family Owner")
        await register_user(self.session, self.member_id, "Family Member")
        self.entitlement = Entitlement(
            user_id=self.owner_id,
            plan="family",
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        self.session.add(self.entitlement)
        await self.session.commit()

    async def asyncTearDown(self):
        await self.session.close()
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)
        await self.engine.dispose()

    async def _create_family_and_join(self):
        family = await create_family(self.session, self.owner_id, "Home Budget")
        code, _ = await create_invite(self.session, self.owner_id)
        await join_family(self.session, self.member_id, code)
        self._last_code = code
        return family, code

    async def test_shared_ledger_is_visible_to_active_family_members(self):
        family, _ = await self._create_family_and_join()
        row = await add_family_transaction(
            self.session, self.member_id, "expense", Decimal("250.00"),
            "MMK", "Groceries", "weekly shopping",
        )
        visible_family, rows = await get_family_transactions(
            self.session, self.owner_id
        )
        self.assertEqual(visible_family.id, family.id)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].id, row.id)
        self.assertEqual(rows[0].created_by_user_id, self.member_id)

    async def test_invite_code_can_only_be_used_once(self):
        await self._create_family_and_join()
        third_user = 910003
        await register_user(self.session, third_user, "Third User")
        with self.assertRaises(ValueError):
            await join_family(self.session, third_user, self._last_code)

    async def test_removed_member_loses_access_to_shared_ledger(self):
        await self._create_family_and_join()
        await remove_family_member(self.session, self.owner_id, self.member_id)
        with self.assertRaises(PermissionError):
            await get_family_transactions(self.session, self.member_id)

    async def test_expired_owner_plan_locks_family_data(self):
        await self._create_family_and_join()
        self.entitlement.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        await self.session.commit()
        with self.assertRaises(PermissionError):
            await add_family_transaction(
                self.session, self.member_id, "expense", Decimal("100"),
                "MMK", "Food",
            )

    async def test_shared_budget_tracks_family_expenses_by_currency(self):
        await self._create_family_and_join()
        await set_family_budget(
            self.session, self.owner_id, "MMK", "monthly", Decimal("1000.00")
        )
        await add_family_transaction(
            self.session, self.member_id, "expense", Decimal("250.00"),
            "MMK", "Groceries",
        )
        await add_family_transaction(
            self.session, self.owner_id, "income", Decimal("5000.00"),
            "MMK", "Salary",
        )
        family, budgets = await get_family_budgets(self.session, self.member_id)
        self.assertEqual(len(budgets), 1)
        spent = await get_family_budget_spend(
            self.session, self.owner_id, "MMK", "monthly", timezone.utc
        )
        self.assertEqual(spent, Decimal("250.00"))

    async def test_regular_member_cannot_change_shared_budget(self):
        await self._create_family_and_join()
        with self.assertRaises(PermissionError):
            await set_family_budget(
                self.session, self.member_id, "MMK", "monthly", Decimal("1000.00")
            )

    async def test_owner_cannot_leave_without_transferring_ownership(self):
        await create_family(self.session, self.owner_id, "Home Budget")
        with self.assertRaises(PermissionError):
            await leave_family(self.session, self.owner_id)

    async def test_non_family_plan_cannot_create_workspace(self):
        await register_user(self.session, 910004, "Free User")
        with self.assertRaises(PermissionError):
            await create_family(self.session, 910004, "Not Allowed")


if __name__ == "__main__":
    unittest.main()
