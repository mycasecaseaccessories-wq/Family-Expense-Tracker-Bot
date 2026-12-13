import os
from alembic import context
from sqlalchemy import engine_from_config, pool
from app.db import Base
import app.extended_db\nimport app.family_db
config=context.config
url=os.getenv("DATABASE_URL","postgresql+psycopg://expense_app:replace_me@db:5432/expense_tracker")
url=url.replace("postgresql+asyncpg://","postgresql+psycopg://")
url=url.replace("postgresql://","postgresql+psycopg://",1) if "://" in url and "+psycopg" not in url else url
config.set_main_option("sqlalchemy.url",url.replace("%","%%"))
target_metadata=Base.metadata
def run_migrations_offline():
 context.configure(url=config.get_main_option("sqlalchemy.url"),target_metadata=target_metadata,literal_binds=True,dialect_opts={"paramstyle":"named"})
 with context.begin_transaction(): context.run_migrations()
def run_migrations_online():
 connectable=engine_from_config(config.get_section(config.config_ini_section),prefix="sqlalchemy.",poolclass=pool.NullPool)
 with connectable.connect() as connection:
  context.configure(connection=connection,target_metadata=target_metadata,compare_type=True)
  with context.begin_transaction(): context.run_migrations()
if context.is_offline_mode(): run_migrations_offline()
else: run_migrations_online()
