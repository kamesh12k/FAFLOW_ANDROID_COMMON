# FAFLOW ERP & GOVERNANCE OS — Opaque-Box E2E Test Suite (`tests_e2e`)

Self-contained, requirement-driven 4-tier E2E test suite strictly isolated from internal application source imports (`B:\FAFLOW_UNIFIED\backend\app` and `B:\GOVERNANCE_FAFLOW_OS\internal`).

## Execution Modes

1. **Offline / Pre-Deployment Mode (default, `FAFLOW_E2E_LIVE` unset)**:
   - Runs harness & crypto self-checks, AST zero-internal-import guard, FAFLOW DS v3 token parity & WCAG 2.2 AA/AAA checks against real artifacts, Alembic linear-head & startup-DDL static checks, Go stdlib protocol self-checks (`go_e2e`), and headless Edge DS v3 UI checks (`ui_e2e`).
   - Tests marked `requires_live_erp`, `requires_live_os`, or `requires_live_db` cleanly **SKIP** with `[LIVE_SERVER_REQUIRED]` / `[LIVE_DB_REQUIRED]`.

2. **Live Mode (`FAFLOW_E2E_LIVE=1` or `--live`)**:
   - Exercises live HTTP endpoints (`FAFLOW_ERP_URL`, `GOVERNANCE_OS_URL`), live PostgreSQL Forced RLS & Alembic migrations (`E2E_DATABASE_URL`), and live Web/Console URLs (`FAFLOW_WEB_URL`, `GOVERNANCE_CONSOLE_URL`).
   - Unreachable targets **FAIL** immediately (zero false passes).

## Quick Commands

```powershell
$py = "C:\Users\kames\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"

# Run all offline/selfcheck Python E2E tests
& $py B:\FAFLOW_UNIFIED\tests_e2e\run_e2e.py --tier all

# Filter by tier or feature
& $py B:\FAFLOW_UNIFIED\tests_e2e\run_e2e.py --tier 1 --feature f15
& $py B:\FAFLOW_UNIFIED\tests_e2e\run_e2e.py --collect-only

# Run Python + Go + Playwright Edge UI suites together
& $py B:\FAFLOW_UNIFIED\tests_e2e\run_e2e.py --tier all --include-go --include-ui

# Run standalone Go suite directly
Push-Location B:\FAFLOW_UNIFIED\tests_e2e\go_e2e
& "B:\GOVERNANCE_FAFLOW_OS\.tools\go\bin\go.exe" test -v ./...
Pop-Location

# Run Playwright Edge UI suite directly
$env:NODE_PATH = "B:\FAFLOW_UNIFIED\frontend\node_modules"
Push-Location B:\FAFLOW_UNIFIED\tests_e2e\ui_e2e
& "B:\GOVERNANCE_FAFLOW_OS\.tools\node\node.exe" B:\FAFLOW_UNIFIED\frontend\node_modules\@playwright\test\cli.js test --config playwright.config.mjs
Pop-Location
```

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `FAFLOW_E2E_LIVE` | `0` (unset) | Set to `1` to enforce live server/DB execution |
| `FAFLOW_ERP_URL` | `http://127.0.0.1:8000` | FAFLOW ERP FastAPI base URL |
| `GOVERNANCE_OS_URL` | `http://127.0.0.1:8080` | GOVERNANCE OS control plane base URL |
| `E2E_DATABASE_URL` | `postgresql://postgres@localhost:5433/governence_test` | PostgreSQL DSN for `psycopg2` RLS & Alembic checks |
| `E2E_INTERNAL_TOKEN` | `dev-internal-token` | `X-Internal-Token` for audit ingestion bridge |
| `E2E_AUDIT_HMAC_KEY` | `e2e-test-audit-hmac-key-32-bytes!` | HMAC-SHA256 key for audit ledger verification |
| `FAFLOW_WEB_URL` | `http://127.0.0.1:5173` | FAFLOW Web frontend URL |
| `GOVERNANCE_CONSOLE_URL` | `http://127.0.0.1:3000` | GOVERNANCE OS Console URL |
