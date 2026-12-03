import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from notes.models import Base

config = context.config
# Only when run from the alembic CLI; the app keeps its own (gunicorn) logging.
if config.config_file_name:
    fileConfig(config.config_file_name)

url = config.get_main_option("sqlalchemy.url") or os.environ.get("DATABASE_URL", "sqlite:///notes.db")
engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
