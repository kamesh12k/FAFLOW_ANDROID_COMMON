"""Feature #3: Centralized Policy & OPA Authorization — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path
from typing import Any

import psycopg2
import pytest

from harness.clients import DatabaseProbe, E2EConfig, OpaqueHttpClient
from harness.domain_fixtures import make_tenant_uuid


def _run_go_policy_test(cfg: E2EConfig, test_pattern: str) -> None:
    go_exe = cfg.os_root / ".tools" / "go" / "bin" / "go.exe"
    cmd_exe = str(go_exe) if go_exe.exists() else "go"
    proc = subprocess.run(
        [cmd_exe, "test", "-C", str(cfg.os_root), "./internal/policy", "-run", test_pattern, "-v"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, (
        f"Go OPA policy verification failed ({test_pattern}):\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


def _obtain_os_token(
    os_client: OpaqueHttpClient,
    *,
    role: str = "InfraAdmin",
    tenant_id: str | None = None,
    username: str = "infra-admin@college.edu",
) -> str:
    env_tok = os.getenv("E2E_BEARER_TOKEN", "").strip()
    if env_tok:
        return env_tok
    tid = tenant_id or make_tenant_uuid("f3-opa")
    resp = os_client.post(
        "/v1/auth/token",
        json={"username": username, "role": role, "tenant_id": tid},
    )
    if resp.status_code == 501:
        pytest.skip("[DEV_SIGNER_DISABLED] GOVERNANCE OS /v1/auth/token returned 501 and E2E_BEARER_TOKEN is unset")
    assert resp.status_code == 200, f"POST /v1/auth/token failed: {resp.status_code} {resp.text}"
    return resp.json()["token"]


def _login_erp(
    erp_client: OpaqueHttpClient,
    *,
    user_env: str,
    pass_env: str,
    default_user: str,
    default_pass: str,
) -> OpaqueHttpClient:
    ident = os.getenv(user_env, default_user)
    pwd = os.getenv(pass_env, default_pass)
    resp = erp_client.post("/auth/login", json={"identifier": ident, "password": pwd})
    if resp.status_code in (401, 403):
        pytest.skip(f"[CREDENTIALS_UNCONFIGURED] Set {user_env}/{pass_env} for live ERP auth")
    if resp.status_code == 429:
        pytest.skip("[RATE_LIMITED] ERP /auth/login rate limited")
    assert resp.status_code == 200, f"ERP login failed: {resp.status_code} {resp.text}"
    tok = resp.json().get("access_token")
    if tok:
        return erp_client.with_tokens(bearer_token=tok)
    return erp_client


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f3
@pytest.mark.requires_live_os
def test_t1_f3_01_infra_admin_creates_node_opa_allow_and_audited(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid("f3-node-allow")
    token = _obtain_os_token(os_client, role="InfraAdmin", tenant_id=tenant_id)
    authed = os_client.with_tokens(bearer_token=token)

    suffix = uuid.uuid4().hex[:8]
    resp = authed.post(
        "/v1/nodes",
        json={
            "hostname": f"e2e-f3-node-{suffix}",
            "primary_ipv4": "10.20.30.40",
            "primary_mac": f"52:54:00:{suffix[:2]}:{suffix[2:4]}:{suffix[4:6]}",
            "arch": "x86_64",
            "cpu_cores": 8,
            "memory_bytes": 17179869184,
        },
    )
    assert resp.status_code in (200, 201, 202), (
        f"Expected OPA ALLOW for InfraAdmin POST /v1/nodes, got {resp.status_code}: {resp.text}"
    )

    audit_resp = authed.get("/v1/audit-logs", params={"limit": 20})
    assert audit_resp.status_code == 200
    items = audit_resp.json().get("items") or []
    assert any(
        ev.get("action") == "node.create" and ev.get("hash")
        for ev in items
    ), f"Expected audited node.create event in /v1/audit-logs: {items}"


@pytest.mark.tier1
@pytest.mark.f3
def test_t1_f3_02_infra_admin_mfa_production_node_delete_opa_obligation(
    e2e_config: E2EConfig,
) -> None:
    """Verify OPA Rego allows PRODUCTION node DELETE when mfa_verified=true and emits mfa_required obligation."""
    _run_go_policy_test(e2e_config, "TestPDP_InfraAdminRole_ProductionDeleteNotBlanketBlocked")


@pytest.mark.tier1
@pytest.mark.f3
@pytest.mark.requires_live_erp
def test_t1_f3_03_system_admin_locks_feature_reflected_in_runtime_policy(
    erp_client: OpaqueHttpClient,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    sysadmin = _login_erp(
        erp_client,
        user_env="E2E_ERP_SYSADMIN_USER",
        pass_env="E2E_ERP_SYSADMIN_PASS",
        default_user="sysadmin",
        default_pass="sysadmin",
    )

    inst_resp = sysadmin.get("/system/institutions")
    assert inst_resp.status_code == 200, f"GET /system/institutions failed: {inst_resp.status_code} {inst_resp.text}"
    institutions = inst_resp.json()
    if not institutions:
        pytest.skip("[NO_INSTITUTIONS] No seeded institution available in ERP")
    inst_id = institutions[0]["id"]

    lock_resp = sysadmin.post(
        f"/system/institutions/{inst_id}/features/FACE_ENROLLMENT/lock",
        json={"notes": "E2E F3 lock verification"},
    )
    assert lock_resp.status_code == 200, f"Lock feature failed: {lock_resp.status_code} {lock_resp.text}"

    try:
        policy_resp = sysadmin.get(f"/system/institutions/{inst_id}/policy")
        assert policy_resp.status_code == 200
        policy_data = policy_resp.json()
        assert policy_data.get("face_enrollment_feature_status") == "LOCKED"
        assert policy_data.get("face_enrollment_allowed") is False
    finally:
        sysadmin.post(
            f"/system/institutions/{inst_id}/features/FACE_ENROLLMENT/unlock",
            json={"notes": "E2E F3 cleanup"},
        )


@pytest.mark.tier1
@pytest.mark.f3
@pytest.mark.requires_live_erp
def test_t1_f3_04_governance_rule_validate_preview_and_commit_writes_history(
    erp_client: OpaqueHttpClient,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    admin = _login_erp(
        erp_client,
        user_env="E2E_ERP_ADMIN_USER",
        pass_env="E2E_ERP_ADMIN_PASS",
        default_user="admin",
        default_pass="admin",
    )

    rules_resp = admin.get("/system/governance/rules")
    assert rules_resp.status_code == 200, f"GET /system/governance/rules failed: {rules_resp.status_code}"
    rules = rules_resp.json()
    if not rules:
        pytest.skip("[NO_RULES] No seeded business rules present")

    target_rule = rules[0]
    key = target_rule["key"]
    original_val = target_rule["value"]
    original_ver = target_rule.get("version", 1)

    preview_resp = admin.post(
        "/system/governance/rules/validate",
        json={"key": key, "value": original_val},
    )
    assert preview_resp.status_code == 200, f"Rule validate failed: {preview_resp.status_code} {preview_resp.text}"
    assert preview_resp.json().get("valid") is True

    update_resp = admin.put(
        f"/system/governance/rules/{key}",
        json={"value": original_val, "reason": "E2E F3 rule update audit check"},
    )
    assert update_resp.status_code == 200, f"PUT rule failed: {update_resp.status_code} {update_resp.text}"
    updated = update_resp.json()
    assert updated.get("version", 0) >= original_ver + 1

    hist_resp = admin.get(f"/system/governance/rules/{key}/history")
    assert hist_resp.status_code == 200
    history = hist_resp.json()
    assert any(h.get("reason") == "E2E F3 rule update audit check" for h in history)


@pytest.mark.tier1
@pytest.mark.f3
@pytest.mark.requires_live_erp
def test_t1_f3_05_principal_switches_enforcement_mode_and_records_audit(
    erp_client: OpaqueHttpClient,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    principal = _login_erp(
        erp_client,
        user_env="E2E_ERP_PRINCIPAL_USER",
        pass_env="E2E_ERP_PRINCIPAL_PASS",
        default_user="principal",
        default_pass="principal",
    )

    cur_resp = principal.get("/policy-settings/enforcement-mode")
    assert cur_resp.status_code == 200
    original_mode = cur_resp.json().get("mode", "STRICT")
    next_mode = "ADVISORY" if original_mode == "STRICT" else "STRICT"

    try:
        patch_resp = principal.patch(
            "/policy-settings/enforcement-mode",
            json={"mode": next_mode, "reason": "E2E F3 enforcement toggle"},
        )
        assert patch_resp.status_code == 200, f"PATCH enforcement-mode failed: {patch_resp.status_code} {patch_resp.text}"
        assert patch_resp.json().get("mode") == next_mode

        audit_resp = principal.get("/policy-settings/enforcement-mode/audit")
        assert audit_resp.status_code == 200
        entries = audit_resp.json()
        assert any(
            e.get("new_mode") == next_mode and e.get("reason") == "E2E F3 enforcement toggle"
            for e in entries
        ), f"Expected enforcement mode audit record, got {entries[:3]}"
    finally:
        principal.patch(
            "/policy-settings/enforcement-mode",
            json={"mode": original_mode, "reason": "E2E F3 restore"},
        )


# ---------------------------------------------------------------------------
# Tier 2: Boundary Value Analysis, Negative & Security Probing (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f3
@pytest.mark.requires_live_db
def test_t2_f3_01_cross_tenant_forced_rls_isolation_probe(
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    tenant_a = make_tenant_uuid("f3-rls-a")
    tenant_b = make_tenant_uuid("f3-rls-b")
    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('infrastructure.nodes'), to_regclass('public.departments');")
            has_os_nodes, has_erp_depts = cur.fetchone()

            if has_os_nodes is not None:
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'governence_app';")
                if cur.fetchone() is None:
                    pytest.skip("[LIVE_DB_UNMIGRATED] governence_app role not provisioned")

                for tid, suffix in ((tenant_a, "a"), (tenant_b, "b")):
                    cur.execute(
                        "INSERT INTO identity.organizations (id, name, display_name, is_active) VALUES (%s, %s, %s, TRUE) ON CONFLICT DO NOTHING;",
                        (tid, f"e2e-rls-org-{tid[:8]}", f"RLS Org {suffix}"),
                    )
                    db_probe.set_tenant_guc(cur, tid)
                    cur.execute(
                        "INSERT INTO identity.projects (id, tenant_id, name) VALUES (%s, %s, 'default') ON CONFLICT DO NOTHING;",
                        (tid, tid),
                    )
                    cur.execute(
                        "INSERT INTO identity.environments (id, tenant_id, project_id, name, environment_type) VALUES (%s, %s, %s, 'dev', 'DEV') ON CONFLICT DO NOTHING;",
                        (tid, tid, tid),
                    )
                    cur.execute(
                        """
                        INSERT INTO infrastructure.nodes (id, tenant_id, project_id, environment_id, hostname, primary_ipv4, primary_mac, status)
                        VALUES (%s, %s, %s, %s, %s, '10.0.0.10', '52:54:00:aa:bb:cc', 'ONLINE');
                        """,
                        (str(uuid.uuid4()), tid, tid, tid, f"rls-host-{suffix}-{tid[:6]}"),
                    )

                cur.execute("SET LOCAL ROLE governence_app;")
                db_probe.set_tenant_guc(cur, tenant_a)
                cur.execute("SELECT count(*) FROM infrastructure.nodes WHERE tenant_id = %s;", (tenant_b,))
                assert cur.fetchone()[0] == 0, "FORCED RLS BREACH: Tenant_A saw Tenant_B nodes!"

                with pytest.raises(psycopg2.Error):
                    cur.execute(
                        """
                        INSERT INTO infrastructure.nodes (id, tenant_id, project_id, environment_id, hostname, primary_ipv4, primary_mac, status)
                        VALUES (%s, %s, %s, %s, 'cross-tenant-evil', '10.0.0.99', '52:54:00:ff:ff:ff', 'ONLINE');
                        """,
                        (str(uuid.uuid4()), tenant_b, tenant_b, tenant_b),
                    )
            elif has_erp_depts is not None:
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'faflow_app';")
                if cur.fetchone() is None:
                    pytest.skip("[LIVE_DB_UNMIGRATED] faflow_app role not provisioned")

                for tid, code in ((tenant_a, "RLSA"), (tenant_b, "RLSB")):
                    db_probe.set_tenant_guc(cur, tid)
                    cur.execute(
                        "INSERT INTO departments (tenant_id, name, code) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING;",
                        (tid, f"Dept {code}", code),
                    )

                cur.execute("SET LOCAL ROLE faflow_app;")
                db_probe.set_tenant_guc(cur, tenant_a)
                cur.execute("SELECT count(*) FROM departments WHERE tenant_id = %s;", (tenant_b,))
                assert cur.fetchone()[0] == 0, "FORCED RLS BREACH: Tenant_A saw Tenant_B departments!"

                with pytest.raises(psycopg2.Error):
                    cur.execute(
                        "INSERT INTO departments (tenant_id, name, code) VALUES (%s, 'Evil Cross Dept', 'EVIL');",
                        (tenant_b,),
                    )
            else:
                pytest.skip("[LIVE_DB_UNMIGRATED] Neither OS nor ERP schema tables present")
    finally:
        conn.rollback()
        conn.close()


@pytest.mark.tier2
@pytest.mark.f3
@pytest.mark.requires_live_os
@pytest.mark.requires_live_db
def test_t2_f3_02_cross_tenant_opa_and_missing_guc_zero_rows(
    os_client: OpaqueHttpClient,
    db_probe: DatabaseProbe,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))
    db_probe.require_db_or_skip()

    # 1. OS OPA + RLS cross-tenant HTTP isolation: Tenant A cannot access Tenant B node
    tenant_a = make_tenant_uuid("f3-cross-a")
    tenant_b = make_tenant_uuid("f3-cross-b")
    tok_b = _obtain_os_token(os_client, role="InfraAdmin", tenant_id=tenant_b)
    tok_a = _obtain_os_token(os_client, role="InfraAdmin", tenant_id=tenant_a)

    node_resp = os_client.with_tokens(bearer_token=tok_b).post(
        "/v1/nodes",
        json={
            "hostname": f"tenant-b-node-{uuid.uuid4().hex[:6]}",
            "primary_ipv4": "10.30.0.10",
            "primary_mac": "52:54:00:11:22:33",
        },
    )
    if node_resp.status_code in (200, 201, 202):
        body = node_resp.json()
        node_b_id = body.get("node_id") or body.get("id") or body.get("resource_id")
        if node_b_id:
            cross_get = os_client.with_tokens(bearer_token=tok_a).get(f"/v1/nodes/{node_b_id}")
            assert cross_get.status_code in (403, 404), (
                f"Cross-tenant GET /v1/nodes/{{id}} leaked resource: {cross_get.status_code}"
            )

    # 2. Missing/empty governence.tenant_id GUC yields 0 rows under non-superuser role
    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('infrastructure.nodes'), to_regclass('public.users');")
            has_nodes, has_users = cur.fetchone()
            if has_nodes is not None:
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'governence_app';")
                if cur.fetchone() is not None:
                    cur.execute("SET LOCAL ROLE governence_app;")
                    db_probe.set_tenant_guc(cur, "")
                    cur.execute("SELECT count(*) FROM infrastructure.nodes;")
                    assert cur.fetchone()[0] == 0
            elif has_users is not None:
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'faflow_app';")
                if cur.fetchone() is not None:
                    cur.execute("SET LOCAL ROLE faflow_app;")
                    db_probe.set_tenant_guc(cur, "")
                    cur.execute("SELECT count(*) FROM users;")
                    assert cur.fetchone()[0] == 0
    finally:
        conn.rollback()
        conn.close()


@pytest.mark.tier2
@pytest.mark.f3
def test_t2_f3_03_opa_mfa_obligation_and_separation_of_duties(
    e2e_config: E2EConfig,
) -> None:
    """Verify OPA denies PRODUCTION node DELETE without MFA and blocks SecurityOfficer self-activation."""
    _run_go_policy_test(
        e2e_config,
        "TestPDP_InfraAdminRole_ProductionDeleteNotBlanketBlocked|TestPDP_SecurityOfficer_ApproverNotRequesterRule|TestPDP_CrossTenant_Blocked|TestPDP_PlatformAdmin_BreakGlass",
    )


@pytest.mark.tier2
@pytest.mark.f3
@pytest.mark.requires_live_erp
def test_t2_f3_04_non_system_admin_blocked_from_feature_control_and_enforcement_mode(
    erp_client: OpaqueHttpClient,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    teacher = _login_erp(
        erp_client,
        user_env="E2E_ERP_TEACHER_USER",
        pass_env="E2E_ERP_TEACHER_PASS",
        default_user="teacher",
        default_pass="teacher",
    )

    r_feat = teacher.post(
        "/system/institutions/1/features/LIVENESS/disable",
        json={"notes": "unauthorized attempt"},
    )
    assert r_feat.status_code == 403, f"Expected 403 for teacher disabling feature, got {r_feat.status_code}"

    r_mode = teacher.patch(
        "/policy-settings/enforcement-mode",
        json={"mode": "ADVISORY", "reason": "unauthorized attempt"},
    )
    assert r_mode.status_code == 403, f"Expected 403 for teacher switching enforcement mode, got {r_mode.status_code}"


@pytest.mark.tier2
@pytest.mark.f3
@pytest.mark.requires_live_erp
def test_t2_f3_05_overlapping_governance_periods_and_invalid_enforcement_mode_rejected(
    erp_client: OpaqueHttpClient,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    principal = _login_erp(
        erp_client,
        user_env="E2E_ERP_PRINCIPAL_USER",
        pass_env="E2E_ERP_PRINCIPAL_PASS",
        default_user="principal",
        default_pass="principal",
    )

    # 1. Invalid enforcement mode -> 400 Bad Request
    r_bad_mode = principal.patch(
        "/policy-settings/enforcement-mode",
        json={"mode": "PERMISSIVE", "reason": "invalid mode"},
    )
    assert r_bad_mode.status_code == 400, (
        f"Expected 400 for invalid enforcement mode 'PERMISSIVE', got {r_bad_mode.status_code}: {r_bad_mode.text}"
    )

    admin = _login_erp(
        erp_client,
        user_env="E2E_ERP_ADMIN_USER",
        pass_env="E2E_ERP_ADMIN_PASS",
        default_user="admin",
        default_pass="admin",
    )

    # 2. Overlapping / inverted governance period times -> 422
    r_bad_periods = admin.put(
        "/system/governance/periods",
        json={
            "periods": [
                {
                    "period_number": 1,
                    "name": "P1",
                    "start_time": "10:00",
                    "end_time": "09:00",
                    "is_enabled": True,
                    "sort_order": 1,
                }
            ]
        },
    )
    assert r_bad_periods.status_code == 422, (
        f"Expected 422 for start_time >= end_time period config, got {r_bad_periods.status_code}: {r_bad_periods.text}"
    )
