import unittest
from app.extended_db import Wallet, WalletTransfer, RecurringSchedule, Debt, Receipt, Entitlement, PlanPrice
from app.db import Base
class ExtendedModelTests(unittest.TestCase):
 def test_extended_tables_registered(self):
  expected={"wallets","wallet_transfers","recurring_schedules","debts","debt_payments","receipts","user_preferences","entitlements","plan_prices"}
  self.assertTrue(expected.issubset(set(Base.metadata.tables)))
 def test_user_scoped_models_have_owner_column(self):
  for model in (Wallet,WalletTransfer,RecurringSchedule,Debt,Receipt,Entitlement):
   self.assertIn("user_id",model.__table__.columns)
 def test_plan_price_has_currency_and_term(self):
  self.assertIn("currency",PlanPrice.__table__.columns); self.assertIn("term",PlanPrice.__table__.columns)
 def test_monthly_report_dedupe_column_exists(self):
  from app.extended_db import UserPreference
  self.assertIn("last_report_month", UserPreference.__table__.columns)
if __name__=="__main__": unittest.main()
