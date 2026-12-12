"""Retired legacy migration script.

FAFLOW database migrations are now managed exclusively via Alembic.
Run:
    alembic upgrade head
"""
import sys


def main() -> None:
    print(
        "ERROR: run_migration.py is retired. "
        "All database migrations are managed via Alembic. "
        "Run 'alembic upgrade head' from B:\\FAFLOW_UNIFIED\\backend instead.",
        file=sys.stderr,
    )
    raise SystemExit(1)


if __name__ == "__main__":
    main()
