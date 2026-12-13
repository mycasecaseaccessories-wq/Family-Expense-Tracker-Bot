from datetime import datetime
from decimal import Decimal
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base
class Wallet(Base):
 __tablename__="wallets"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 name:Mapped[str]=mapped_column(String(64)); currency:Mapped[str]=mapped_column(String(3))
 opening_balance:Mapped[Decimal]=mapped_column(Numeric(14,2),default=Decimal("0"))
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
 __table_args__=(UniqueConstraint("user_id","name",name="uq_wallet_user_name"),)
class WalletTransfer(Base):
 __tablename__="wallet_transfers"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 from_wallet_id:Mapped[int]=mapped_column(ForeignKey("wallets.id",ondelete="CASCADE"))
 to_wallet_id:Mapped[int]=mapped_column(ForeignKey("wallets.id",ondelete="CASCADE"))
 amount:Mapped[Decimal]=mapped_column(Numeric(14,2)); currency:Mapped[str]=mapped_column(String(3))
 note:Mapped[str]=mapped_column(String(255),default="")
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class RecurringSchedule(Base):
 __tablename__="recurring_schedules"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 kind:Mapped[str]=mapped_column(String(8)); amount:Mapped[Decimal]=mapped_column(Numeric(14,2))
 currency:Mapped[str]=mapped_column(String(3)); category:Mapped[str]=mapped_column(String(64))
 note:Mapped[str]=mapped_column(String(500),default=""); frequency:Mapped[str]=mapped_column(String(12))
 next_run_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
 active:Mapped[bool]=mapped_column(Boolean,default=True)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class Debt(Base):
 __tablename__="debts"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 direction:Mapped[str]=mapped_column(String(12)); person:Mapped[str]=mapped_column(String(100))
 currency:Mapped[str]=mapped_column(String(3)); principal:Mapped[Decimal]=mapped_column(Numeric(14,2))
 outstanding:Mapped[Decimal]=mapped_column(Numeric(14,2)); note:Mapped[str]=mapped_column(String(500),default="")
 status:Mapped[str]=mapped_column(String(12),default="open")
 due_date:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class DebtPayment(Base):
 __tablename__="debt_payments"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 debt_id:Mapped[int]=mapped_column(ForeignKey("debts.id",ondelete="CASCADE"),index=True)
 amount:Mapped[Decimal]=mapped_column(Numeric(14,2)); paid_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class Receipt(Base):
 __tablename__="receipts"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 transaction_id:Mapped[int|None]=mapped_column(ForeignKey("transactions.id",ondelete="SET NULL"),nullable=True)
 telegram_file_id:Mapped[str]=mapped_column(String(512)); caption:Mapped[str]=mapped_column(String(500),default="")
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class UserPreference(Base):
 __tablename__="user_preferences"
 user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),primary_key=True)
 monthly_report_enabled:Mapped[bool]=mapped_column(Boolean,default=False)
 report_day:Mapped[int]=mapped_column(Integer,default=1)
 last_report_month:Mapped[str|None]=mapped_column(String(7),nullable=True)
 updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())
class Entitlement(Base):
 __tablename__="entitlements"
 user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),primary_key=True)
 plan:Mapped[str]=mapped_column(String(16),default="free")
 expires_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
 granted_by:Mapped[int|None]=mapped_column(BigInteger,nullable=True)
 updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())
class PlanPrice(Base):
 __tablename__="plan_prices"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 plan:Mapped[str]=mapped_column(String(16)); term:Mapped[str]=mapped_column(String(16))
 currency:Mapped[str]=mapped_column(String(3)); amount:Mapped[Decimal]=mapped_column(Numeric(14,2))
 active:Mapped[bool]=mapped_column(Boolean,default=True)
 __table_args__=(UniqueConstraint("plan","term","currency",name="uq_plan_term_currency"),)


class MembershipPlan(Base):
 __tablename__="membership_plans"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 code:Mapped[str]=mapped_column(String(32),unique=True,index=True)
 name:Mapped[str]=mapped_column(String(64))
 description:Mapped[str]=mapped_column(String(500),default="")
 features:Mapped[dict]=mapped_column(JSON,default=dict)
 active:Mapped[bool]=mapped_column(Boolean,default=True)
 sort_order:Mapped[int]=mapped_column(Integer,default=0)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
 updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())


class MembershipOrder(Base):
 __tablename__="membership_orders"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
 plan_code:Mapped[str]=mapped_column(String(32))
 term:Mapped[str]=mapped_column(String(16))
 currency:Mapped[str]=mapped_column(String(3),default="XTR")
 amount:Mapped[int]=mapped_column(Integer)
 payload:Mapped[str]=mapped_column(String(128),unique=True,index=True)
 status:Mapped[str]=mapped_column(String(16),default="pending",index=True)
 telegram_payment_charge_id:Mapped[str|None]=mapped_column(String(128),nullable=True,unique=True)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
 paid_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
