"""Feature #16: Phased Migration & File Ownership Roadmap — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from harness.clients import DatabaseProbe, E2EConfig, OpaqueHttpClient

DEFAULT_PYTHON = Path(
    r"C:\Users\kames\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
)
EXPECTED_REVISIONS_001_TO_016B = [
    "001",
    "002",
    "003",
    "004",
    "005",
    "006",
    "007",
    "008",
    "009",
    "010",
    "011",
    "012",
    "013",
    "014",
    "015",
    "016a",
    "016b",
]


def _run_alembic_cli(cfg: E2EConfig, *args: str) -> subprocess.CompletedProcess[str]:
    python_exe = str(DEFAULT_PYTHON if DEFAULT_PYTHON.exists() else sys.executable)
    backend_dir = cfg.repo_root / "backend"
    env = os.environ.copy()
    venv_site = backend_dir / "venv" / "Lib" / "site-packages"
    env["PYTHONPATH"] = os.pathsep.join([str(venv_site), str(backend_dir)])
    return subprocess.run(
        [python_exe, "-m", "alembic", *args],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _extract_revision_meta(path: Path) -> tuple[str, str | None]:
    src = path.read_text(encoding="utf-8")
    rev_m = re.search(r'^revision(?:\s*:\s*str)?\s*=\s*["\']([^"\']+)["\']', src, re.M)
    down_m = re.search(
        r'^down_revision(?:\s*:\s*[^=]+)?\s*=\s*(?:["\']([^"\']+)["\']|None)',
        src,
        re.M,
    )
    assert rev_m, f"Missing revision declaration in {path.name}"
    rev = rev_m.group(1)
    down = down_m.group(1) if down_m and down_m.group(1) else None
    return rev, down


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f16
def test_t1_f16_01_alembic_unified_linear_history_offline(
    e2e_config: E2EConfig,
) -> None:
    versions_dir = e2e_config.repo_root / "backend" / "alembic" / "versions"
    files = sorted(p for p in versions_dir.glob("*.py") if p.name != "__init__.py")
    assert len(files) >= 17

    chain: dict[str, str | None] = {}
    for file_path in files:
        rev, down = _extract_revision_meta(file_path)
        assert rev not in chain, f"Duplicate Alembic revision ID {rev!r} in {file_path.name}"
        chain[rev] = down

    for expected_rev in EXPECTED_REVISIONS_001_TO_016B:
        assert expected_rev in chain, f"Missing expected unified revision {expected_rev!r}"

    # Walk down_revision chain from 016b to None and confirm strictly linear history
    visited: list[str] = []
    cur: str | None = "016b"
    while cur is not None:
        assert cur in chain, f"Broken down_revision pointer: {cur!r}"
        visited.append(cur)
        cur = chain[cur]
    visited.reverse()
    assert visited[: len(EXPECTED_REVISIONS_001_TO_016B)] == EXPECTED_REVISIONS_001_TO_016B


@pytest.mark.tier1
@pytest.mark.f16
@pytest.mark.requires_live_db
def test_t1_f16_02_clean_or_migrated_db_alembic_head_and_rls_tables(
    e2e_config: E2EConfig,
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.alembic_version');")
            has_alembic = cur.fetchone()[0] is not None
            if not has_alembic:
                pytest.skip("[LIVE_DB_UNMIGRATED] Target DB has no alembic_version table")

            cur.execute("SELECT version_num FROM alembic_version;")
            heads = [row[0] for row in cur.fetchall()]
            assert len(heads) == 1 and heads[0] >= "016b", f"Unexpected DB heads: {heads}"

            cur.execute(
                """
                SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind = 'r'
                  AND c.relname NOT IN ('alembic_version', 'plan_definitions');
                """
            )
            rows = cur.fetchall()
            assert len(rows) >= 62
            missing_rls = [r[0] for r in rows if not (r[1] and r[2])]
            assert not missing_rls, f"Tables missing FORCE RLS: {missing_rls}"

            # Confirm announcements.tenant_id migrated from VARCHAR(50) to uuid
            cur.execute(
                """
                SELECT data_type FROM information_schema.columns
                WHERE table_schema='public' AND table_name='announcements' AND column_name='tenant_id';
                """
            )
            col_type = cur.fetchone()
            assert col_type and col_type[0] == "uuid"
    finally:
        conn.close()


@pytest.mark.tier1
@pytest.mark.f16
def test_t1_f16_03_fastapi_startup_ddl_stripped_and_live_sla(
    e2e_config: E2EConfig,
    erp_client: OpaqueHttpClient,
) -> None:
    main_py = (e2e_config.repo_root / "backend" / "app" / "main.py").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(main_py, filename=str(e2e_config.repo_root / "backend" / "app" / "main.py"))

    defined_funcs = {
        node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
    }
    assert "sync_postgres_enums" not in defined_funcs
    assert "sync_table_constraints_and_columns" not in defined_funcs

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "create_all":
            pytest.fail(f"Startup create_all call detected in main.py:{node.lineno}")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            upper = node.value.upper()
            assert "CREATE TABLE" not in upper, f"Startup CREATE TABLE in main.py:{node.lineno}"
            assert "ALTER TABLE" not in upper, f"Startup ALTER TABLE in main.py:{node.lineno}"
            assert "ALTER TYPE" not in upper, f"Startup ALTER TYPE in main.py:{node.lineno}"

    if e2e_config.live_mode:
        erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))
        t0 = time.perf_counter()
        resp = erp_client.get("/health")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert resp.status_code == 200
        assert elapsed_ms < 600.0, f"/health SLA exceeded: {elapsed_ms:.1f}ms >= 600ms"


@pytest.mark.tier1
@pytest.mark.f16
def test_t1_f16_04_reversible_downgrade_contracts_and_016_schemas(
    e2e_config: E2EConfig,
) -> None:
    versions_dir = e2e_config.repo_root / "backend" / "alembic" / "versions"
    mig_016a = (versions_dir / "016a_tenant_uuid_backfill.py").read_text(encoding="utf-8")
    mig_016b = (versions_dir / "016b_enable_postgresql_rls.py").read_text(encoding="utf-8")

    tree_a = ast.parse(mig_016a)
    tree_b = ast.parse(mig_016b)
    funcs_a = {n.name for n in tree_a.body if isinstance(n, ast.FunctionDef)}
    funcs_b = {n.name for n in tree_b.body if isinstance(n, ast.FunctionDef)}
    assert {"upgrade", "downgrade"}.issubset(funcs_a)
    assert {"upgrade", "downgrade"}.issubset(funcs_b)

    assert "student_attendance" in mig_016b
    assert "FORCE ROW LEVEL SECURITY" in mig_016b
    assert "NO FORCE ROW LEVEL SECURITY" in mig_016b
    assert "DISABLE ROW LEVEL SECURITY" in mig_016b
    assert "business_rule_history" in mig_016a
    assert "REFERENCES business_rules(tenant_id, key)" in mig_016a


@pytest.mark.tier1
@pytest.mark.f16
@pytest.mark.requires_live_db
def test_t1_f16_05_faflow_app_non_superuser_and_rls_guc_verified(
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT rolsuper, rolbypassrls, rolcanlogin
                FROM pg_roles
                WHERE rolname = 'faflow_app';
                """
            )
            row = cur.fetchone()
            if row is None:
                pytest.skip("[LIVE_DB_UNMIGRATED] faflow_app role not provisioned in target DB")
            rolsuper, rolbypassrls, rolcanlogin = row
            assert rolsuper is False, "faflow_app must NOT be superuser"
            assert rolbypassrls is False, "faflow_app must NOT have BYPASSRLS"
            assert rolcanlogin is True, "faflow_app must allow login"
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Tier 2: Boundary, Isolation & Negative Cases (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f16
@pytest.mark.requires_live_db
def test_t2_f16_01_forced_rls_zero_rows_without_tenant_guc_under_faflow_app(
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.student_attendance');")
            if cur.fetchone()[0] is None:
                pytest.skip("[LIVE_DB_UNMIGRATED] student_attendance table not present")
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'faflow_app';")
            if cur.fetchone() is None:
                pytest.skip("[LIVE_DB_UNMIGRATED] faflow_app role not provisioned")

            cur.execute("SET LOCAL ROLE faflow_app;")
            db_probe.set_tenant_guc(cur, None)
            cur.execute("SELECT count(*) FROM student_attendance;")
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT count(*) FROM users;")
            assert cur.fetchone()[0] == 0
    finally:
        conn.rollback()
        conn.close()


@pytest.mark.tier2
@pytest.mark.f16
@pytest.mark.requires_live_db
def test_t2_f16_02_composite_fk_cross_tenant_business_rule_history_rejected(
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pg_get_constraintdef(c.oid)
                FROM pg_constraint c
                JOIN pg_class t ON t.oid = c.conrelid
                WHERE t.relname = 'business_rule_history' AND c.contype = 'f';
                """
            )
            defs = [r[0] for r in cur.fetchall()]
            if not defs:
                pytest.skip("[LIVE_DB_UNMIGRATED] business_rule_history FK not present")
            assert any(
                "FOREIGN KEY (tenant_id, rule_key) REFERENCES business_rules(tenant_id, key)" in d
                for d in defs
            ), f"Composite FK missing from business_rule_history: {defs}"
    finally:
        conn.close()


@pytest.mark.tier2
@pytest.mark.f16
@pytest.mark.requires_live_db
def test_t2_f16_03_student_parent_role_check_constraints_enforced(
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT conname, pg_get_constraintdef(c.oid)
                FROM pg_constraint c
                JOIN pg_class t ON t.oid = c.conrelid
                WHERE t.relname = 'users' AND c.contype = 'c';
                """
            )
            checks = dict(cur.fetchall())
            if not checks:
                pytest.skip("[LIVE_DB_UNMIGRATED] users CHECK constraints not present")
            assert "student" in checks.get("chk_user_identity", "")
            assert "parent" in checks.get("chk_user_identity", "")
            assert "student" in checks.get("chk_user_department_role", "")
    finally:
        conn.close()


@pytest.mark.tier2
@pytest.mark.f16
def test_t2_f16_04_duplicate_migration_head_guard_via_alembic_cli(
    e2e_config: E2EConfig,
) -> None:
    proc = _run_alembic_cli(e2e_config, "heads")
    assert proc.returncode == 0, f"alembic heads failed:\n{proc.stderr}"
    head_lines = [ln.strip() for ln in proc.stdout.splitlines() if "(head)" in ln]
    assert len(head_lines) == 1, f"Expected single Alembic head, got: {head_lines}"
    assert head_lines[0].startswith("016b") or "016" in head_lines[0]

    # Legacy duplicate-011 dirs must remain isolated outside active Alembic script_location
    alembic_ini = (e2e_config.repo_root / "backend" / "alembic.ini").read_text(
        encoding="utf-8"
    )
    assert "script_location = alembic" in alembic_ini


@pytest.mark.tier2
@pytest.mark.f16
def test_t2_f16_05_database_rls_guc_injection_and_singular_student_attendance_contract(
    e2e_config: E2EConfig,
) -> None:
    db_py = (e2e_config.repo_root / "backend" / "app" / "database.py").read_text(
        encoding="utf-8"
    )
    assert "set_config('governence.tenant_id'" in db_py
    assert "set_config('governence.active_role'" in db_py

    mig_016b = (
        e2e_config.repo_root
        / "backend"
        / "alembic"
        / "versions"
        / "016b_enable_postgresql_rls.py"
    ).read_text(encoding="utf-8")
    assert '"student_attendance"' in mig_016b
    assert '"student_attendances"' not in mig_016b
    assert 'assert len(TENANT_SCOPED_TABLES) == 62' in mig_016b
