# Database setup

The backend's Alembic revision chain is the authoritative schema for this project. It includes the current tenant, governance, student attendance, import, policy, and class-incharge features. The older `schema.sql`, `seed.sql`, and SQL files in this directory are historical artifacts and do not represent the latest application schema.

## Fresh database or upgrade

Create a PostgreSQL database and configure the backend environment (`DATABASE_URL` and the required settings from `backend/.env.example`). Then apply the full revision chain:

```powershell
cd backend
alembic upgrade head
```

Use the same command for upgrades. Review pending revisions and take a verified backup before applying migrations to production. Do not apply the legacy top-level `schema.sql` to a current deployment.

The current revision chain is in `backend/alembic/versions/`. Database models live in `backend/app/models/` and are the metadata source used by Alembic.

## Development data

Use the backend's supported seed/bootstrap process for local development. Do not run the old top-level `seed.sql` against production; it creates demonstration accounts and targets the legacy schema.

## Operational safety

- Back up and verify restore capability before schema changes.
- Run migrations once as a deployment step, not from every application worker at startup.
- Keep production database credentials outside source control.
- Preserve tenant isolation and row-level security policies when changing tables or indexes.
