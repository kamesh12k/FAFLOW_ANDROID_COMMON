import os
import sys
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from alembic import context

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.config import settings
from app.database import Base
import app.models  # noqa: F401 - register all 63 domain models

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# SQL-only performance / partial indexes intentionally maintained in migrations
# outside SQLAlchemy ORM model declarations.
_SQL_ONLY_INDEX_EXACT = {
    "uq_system_settings_key_global",
    "uq_students_register_number",
    "uq_institutions_tenant_id",
}


def get_url() -> str:
    url = (
        os.environ.get("MIGRATION_DATABASE_URL")
        or os.environ.get("DATABASE_URL")
        or settings.DATABASE_URL
    )
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


def include_object(object, name, type_, reflected, compare_to):
    # Ignore reflected DB-only idx_* / partial indexes not declared on ORM models,
    # while never suppressing metadata-declared indexes/tables/columns (reflected=False).
    if type_ == "index" and reflected and compare_to is None and name:
        if name.startswith("idx_") or name in _SQL_ONLY_INDEX_EXACT:
            return False
    return True


def run_migrations_offline() -> None:
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        include_object=include_object,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = get_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
