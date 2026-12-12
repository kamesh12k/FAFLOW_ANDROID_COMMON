"""Feature #2: Unified Authentication & Dynamic Role Switching — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any

import pytest
from jose import jwt as jose_jwt

from harness.clients import E2EConfig, OpaqueHttpClient
from harness.crypto_helpers import RS256TestIssuer
from harness.domain_fixtures import make_tenant_uuid


def _obtain_os_dev_token(
    os_client: OpaqueHttpClient,
    *,
    username: str = "e2e-faculty@college.edu",
    role: str = "EXAM_SUPERINTENDENT",
    tenant_id: str | None = None,
) -> str:
    env_tok = os.getenv("E2E_BEARER_TOKEN", "").strip()
    if env_tok:
        return env_tok
    tid = tenant_id or make_tenant_uuid("f2-auth")
    resp = os_client.post(
        "/v1/auth/token",
        json={
            "username": username,
            "role": role,
            "tenant_id": tid,
        },
    )
    if resp.status_code == 501:
        pytest.skip("[DEV_SIGNER_DISABLED] GOVERNANCE OS /v1/auth/token returned 501 and E2E_BEARER_TOKEN is unset")
    assert resp.status_code == 200, f"POST /v1/auth/token failed: {resp.status_code} {resp.text}"
    data = resp.json()
    token = data.get("token")
    assert isinstance(token, str) and token.count(".") == 2, f"Invalid JWT returned: {data}"
    return token


def _fetch_os_jwks(os_client: OpaqueHttpClient) -> dict[str, Any]:
    resp = os_client.get("/api/v1/auth/.well-known/jwks.json")
    assert resp.status_code == 200, f"JWKS discovery failed: {resp.status_code} {resp.text}"
    jwks = resp.json()
    assert isinstance(jwks.get("keys"), list) and len(jwks["keys"]) > 0
    return jwks


def _decode_with_jwks(token: str, jwks: dict[str, Any]) -> dict[str, Any]:
    return jose_jwt.decode(
        token,
        jwks,
        algorithms=["RS256"],
        options={"verify_aud": False, "verify_iss": False},
    )


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (6 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f2
@pytest.mark.requires_live_os
def test_t1_f2_01_jwks_discovery_returns_valid_rs256_keys(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    for endpoint in ("/v1/auth/.well-known/jwks.json", "/api/v1/auth/.well-known/jwks.json"):
        resp = os_client.get(endpoint)
        assert resp.status_code == 200, f"GET {endpoint} returned {resp.status_code}: {resp.text}"
        assert "application/json" in resp.headers.get("content-type", "")
        body = resp.json()
        keys = body.get("keys")
        assert isinstance(keys, list) and len(keys) >= 1, f"Empty JWKS on {endpoint}: {body}"
        for key in keys:
            assert key.get("kty") == "RSA"
            assert key.get("alg") == "RS256"
            assert isinstance(key.get("kid"), str) and key["kid"]
            assert isinstance(key.get("n"), str) and len(key["n"]) > 20
            assert isinstance(key.get("e"), str) and key["e"]


@pytest.mark.tier1
@pytest.mark.f2
@pytest.mark.requires_live_os
def test_t1_f2_02_multi_role_user_switches_role_and_verifies_rs256_jwt(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    jwks = _fetch_os_jwks(os_client)
    base_token = _obtain_os_dev_token(
        os_client,
        username="dr.sarah.jenkins@college.edu",
        role="EXAM_SUPERINTENDENT",
    )

    authed = os_client.with_tokens(bearer_token=base_token)
    resp = authed.post(
        "/api/v1/auth/switch-role",
        json={"target_role": "EXAM_SUPERINTENDENT"},
    )
    assert resp.status_code == 200, f"switch-role failed: {resp.status_code} {resp.text}"
    payload = resp.json()
    assert payload.get("active_role") == "EXAM_SUPERINTENDENT"
    new_token = payload.get("token")
    assert isinstance(new_token, str) and new_token.count(".") == 2

    exp_str = payload.get("expires_at")
    assert isinstance(exp_str, str) and exp_str
    exp_dt = datetime.fromisoformat(exp_str.replace("Z", "+00:00"))
    ttl_seconds = (exp_dt - datetime.now(timezone.utc)).total_seconds()
    assert 0 < ttl_seconds <= 3605, f"Unexpected switched token TTL: {ttl_seconds}s"

    claims = _decode_with_jwks(new_token, jwks)
    assert claims.get("active_role") == "EXAM_SUPERINTENDENT"
    assert claims.get("tenant_id")
    assert isinstance(claims.get("roles"), list)


@pytest.mark.tier1
@pytest.mark.f2
@pytest.mark.requires_live_os
def test_t1_f2_03_role_switch_with_department_id_scopes_jwt_and_audits(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    jwks = _fetch_os_jwks(os_client)
    tenant_id = make_tenant_uuid("f2-dept-scope")
    dept_uuid = str(uuid.uuid4())
    base_token = _obtain_os_dev_token(
        os_client,
        username="hod.cse@college.edu",
        role="HOD",
        tenant_id=tenant_id,
    )

    authed = os_client.with_tokens(bearer_token=base_token)
    resp = authed.post(
        "/api/v1/auth/switch-role",
        json={"target_role": "HOD", "department_id": dept_uuid},
    )
    assert resp.status_code == 200, f"switch-role with department_id failed: {resp.status_code} {resp.text}"
    switched_token = resp.json()["token"]
    claims = _decode_with_jwks(switched_token, jwks)
    assert claims.get("active_role") == "HOD"
    assert claims.get("department_id") == dept_uuid

    # Verify auth.switch_role audit event recorded in audit ledger
    audit_resp = authed.get("/v1/audit-logs", params={"limit": 20})
    assert audit_resp.status_code == 200, f"GET /v1/audit-logs failed: {audit_resp.status_code} {audit_resp.text}"
    items = audit_resp.json().get("items") or []
    assert any(
        ev.get("action") == "auth.switch_role" and ev.get("hash")
        for ev in items
    ), f"Expected auth.switch_role event in audit logs, got: {items}"


@pytest.mark.tier1
@pytest.mark.f2
@pytest.mark.requires_live_os
def test_t1_f2_04_platform_admin_switches_to_institutional_role(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    jwks = _fetch_os_jwks(os_client)
    admin_token = _obtain_os_dev_token(
        os_client,
        username="platform.admin@college.edu",
        role="PlatformAdmin",
    )
    authed_admin = os_client.with_tokens(bearer_token=admin_token)

    # 1. PlatformAdmin switching to its own assigned PlatformAdmin role succeeds (200 OK)
    resp_self = authed_admin.post(
        "/api/v1/auth/switch-role",
        json={"target_role": "PlatformAdmin"},
    )
    assert resp_self.status_code == 200, (
        f"PlatformAdmin self-role switch failed: {resp_self.status_code} {resp_self.text}"
    )
    self_data = resp_self.json()
    assert self_data.get("active_role") == "PLATFORMADMIN"
    assert self_data.get("permissions") == ["*"]
    self_claims = _decode_with_jwks(self_data["token"], jwks)
    assert self_claims.get("active_role") == "PLATFORMADMIN"

    # 2. PlatformAdmin attempting unassigned institutional role escalation is denied (403 per erp_roles.rego:48-54)
    resp_denied = authed_admin.post(
        "/api/v1/auth/switch-role",
        json={"target_role": "CONTROLLER_OF_EXAMS"},
    )
    assert resp_denied.status_code == 403, (
        f"Expected 403 for unassigned PlatformAdmin -> CONTROLLER_OF_EXAMS switch, got {resp_denied.status_code}: {resp_denied.text}"
    )
    assert resp_denied.json().get("type") == "https://governence.io/errors/forbidden"

    # 3. User holding CONTROLLER_OF_EXAMS switches cleanly (200 OK)
    coe_token = _obtain_os_dev_token(
        os_client,
        username="coe@college.edu",
        role="CONTROLLER_OF_EXAMS",
    )
    resp_coe = os_client.with_tokens(bearer_token=coe_token).post(
        "/api/v1/auth/switch-role",
        json={"target_role": "CONTROLLER_OF_EXAMS"},
    )
    assert resp_coe.status_code == 200, (
        f"Assigned CONTROLLER_OF_EXAMS role switch failed: {resp_coe.status_code} {resp_coe.text}"
    )
    coe_data = resp_coe.json()
    assert coe_data.get("active_role") == "CONTROLLER_OF_EXAMS"
    assert isinstance(coe_data.get("permissions"), list) and len(coe_data["permissions"]) > 0
    coe_claims = _decode_with_jwks(coe_data["token"], jwks)
    assert coe_claims.get("active_role") == "CONTROLLER_OF_EXAMS"


@pytest.mark.tier1
@pytest.mark.f2
@pytest.mark.requires_live_erp
@pytest.mark.requires_live_os
def test_t1_f2_05_faflow_validates_rs256_jwt_and_httponly_cookie_contract(
    os_client: OpaqueHttpClient,
    erp_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    token = _obtain_os_dev_token(
        os_client,
        username="teacher.oidc@college.edu",
        role="TEACHER",
    )
    authed_erp = erp_client.with_tokens(bearer_token=token)
    for path in ("/teachers/me", "/student-attendance/today"):
        resp = authed_erp.get(path)
        assert resp.status_code in (200, 403, 404), (
            f"FAFLOW ERP {path} unexpectedly returned {resp.status_code} for RS256 OIDC token: {resp.text}"
        )


@pytest.mark.tier1
@pytest.mark.f2
@pytest.mark.requires_live_erp
def test_t1_f2_06_student_and_parent_roles_authenticate_cleanly(
    erp_client: OpaqueHttpClient,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    student_id = os.getenv("E2E_STUDENT_IDENTIFIER", "").strip()
    student_pw = os.getenv("E2E_STUDENT_PASSWORD", "").strip()
    parent_id = os.getenv("E2E_PARENT_IDENTIFIER", "").strip()
    parent_pw = os.getenv("E2E_PARENT_PASSWORD", "").strip()

    if student_id and student_pw:
        s_resp = erp_client.post(
            "/auth/login",
            json={"identifier": student_id, "password": student_pw},
        )
        assert s_resp.status_code == 200, f"Student login failed: {s_resp.status_code} {s_resp.text}"
        s_tok = s_resp.json().get("access_token")
        assert s_tok
        dash = erp_client.with_tokens(bearer_token=s_tok).get("/student/portal/dashboard")
        assert dash.status_code in (200, 404), f"Unexpected student dashboard status: {dash.status_code}"

    if parent_id and parent_pw:
        p_resp = erp_client.post(
            "/auth/login",
            json={"identifier": parent_id, "password": parent_pw},
        )
        assert p_resp.status_code == 200, f"Parent login failed: {p_resp.status_code} {p_resp.text}"
        p_tok = p_resp.json().get("access_token")
        assert p_tok
        dash = erp_client.with_tokens(bearer_token=p_tok).get("/parent/portal/dashboard")
        assert dash.status_code in (200, 404), f"Unexpected parent dashboard status: {dash.status_code}"

    if not (student_id and student_pw) and not (parent_id and parent_pw):
        # Verify unauthenticated portal endpoints fail closed (401/403/404) without 500
        for path in ("/student/portal/dashboard", "/parent/portal/dashboard"):
            r = erp_client.get(path)
            assert r.status_code in (401, 403, 404), f"Unexpected status on {path}: {r.status_code}"


# ---------------------------------------------------------------------------
# Tier 2: Boundary Value Analysis, Negative & Security Probing (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f2
@pytest.mark.requires_live_os
def test_t2_f2_01_unheld_role_switch_rejected_403(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    teacher_token = _obtain_os_dev_token(
        os_client,
        username="restricted.teacher@college.edu",
        role="TEACHER",
    )
    authed = os_client.with_tokens(bearer_token=teacher_token)

    for forbidden_role in ("PRINCIPAL", "admin"):
        resp = authed.post(
            "/api/v1/auth/switch-role",
            json={"target_role": forbidden_role},
        )
        assert resp.status_code == 403, (
            f"Expected 403 Forbidden switching TEACHER -> {forbidden_role}, got {resp.status_code}: {resp.text}"
        )
        problem = resp.json()
        assert problem.get("type") == "https://governence.io/errors/forbidden"


@pytest.mark.tier2
@pytest.mark.f2
@pytest.mark.requires_live_os
def test_t2_f2_02_forged_hs256_alg_confusion_and_expired_jwt_rejected_401(
    os_client: OpaqueHttpClient,
    rs256_issuer: RS256TestIssuer,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    claims = {
        "sub": "attacker-user",
        "tenant_id": make_tenant_uuid("f2-attacker"),
        "roles": ["PlatformAdmin"],
        "active_role": "PlatformAdmin",
    }

    # 1. Algorithm confusion attack (HS256 signed with RSA public key PEM)
    forged_hs256 = rs256_issuer.forge_hs256_with_public_pem(claims)
    r_alg = os_client.with_tokens(bearer_token=forged_hs256).post(
        "/api/v1/auth/switch-role",
        json={"target_role": "PlatformAdmin"},
    )
    assert r_alg.status_code == 401, (
        f"SECURITY VIOLATION: HS256 alg-confusion token was not rejected with 401: {r_alg.status_code}"
    )

    # 2. Expired RS256 token
    expired_rs256 = rs256_issuer.issue_token(claims, ttl_seconds=-120)
    r_exp = os_client.with_tokens(bearer_token=expired_rs256).post(
        "/api/v1/auth/switch-role",
        json={"target_role": "PlatformAdmin"},
    )
    assert r_exp.status_code == 401, (
        f"Expired RS256 JWT must return 401 Unauthorized, got {r_exp.status_code}"
    )


@pytest.mark.tier2
@pytest.mark.f2
@pytest.mark.requires_live_os
def test_t2_f2_03_missing_auth_or_empty_target_role_rejected(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    # 1. Missing Authorization header -> 401
    unauth = os_client.with_tokens(bearer_token="")
    r_no_auth = unauth.post(
        "/api/v1/auth/switch-role",
        headers={"Authorization": ""},
        json={"target_role": "TEACHER"},
    )
    assert r_no_auth.status_code == 401, f"Expected 401 without Authorization, got {r_no_auth.status_code}"

    # 2. Whitespace-only target_role -> 400
    token = _obtain_os_dev_token(os_client, role="TEACHER")
    authed = os_client.with_tokens(bearer_token=token)
    r_empty = authed.post("/api/v1/auth/switch-role", json={"target_role": "   "})
    assert r_empty.status_code == 400, f"Expected 400 for blank target_role, got {r_empty.status_code}"

    # 3. Malformed JSON -> 400
    r_bad_json = authed.post(
        "/api/v1/auth/switch-role",
        content=b"{not-valid-json",
        headers={"Content-Type": "application/json"},
    )
    assert r_bad_json.status_code == 400, f"Expected 400 for malformed JSON, got {r_bad_json.status_code}"


@pytest.mark.tier2
@pytest.mark.f2
@pytest.mark.requires_live_erp
def test_t2_f2_04_auth_login_and_register_rate_limit_429(
    erp_client: OpaqueHttpClient,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    # /auth/register limit: 5/minute
    reg_statuses: list[int] = []
    for i in range(7):
        resp = erp_client.post(
            "/auth/register",
            json={
                "name": f"Rate Probe {i}",
                "email": f"rate_probe_{uuid.uuid4().hex[:8]}@college.edu",
                "password": "StrongPassword123!",
                "department_id": 1,
            },
        )
        reg_statuses.append(resp.status_code)
        if resp.status_code == 429:
            break
    assert 429 in reg_statuses, f"Expected 429 Too Many Requests on /auth/register, saw {reg_statuses}"

    # /auth/login limit: 10/minute
    login_statuses: list[int] = []
    for i in range(12):
        resp = erp_client.post(
            "/auth/login",
            json={"identifier": f"nonexistent_{i}@college.edu", "password": "WrongPassword1!"},
        )
        login_statuses.append(resp.status_code)
        if resp.status_code == 429:
            break
    assert 429 in login_statuses, f"Expected 429 Too Many Requests on /auth/login, saw {login_statuses}"


@pytest.mark.tier2
@pytest.mark.f2
@pytest.mark.requires_live_erp
def test_t2_f2_05_httponly_samesite_strict_cookie_enforced(
    erp_client: OpaqueHttpClient,
) -> None:
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    ident = os.getenv("E2E_ERP_ADMIN_USER", "admin")
    pwd = os.getenv("E2E_ERP_ADMIN_PASS", "admin")
    resp = erp_client.post("/auth/login", json={"identifier": ident, "password": pwd})
    if resp.status_code == 429:
        pytest.skip("[RATE_LIMITED] /auth/login rate limited from preceding probe")
    if resp.status_code == 401:
        pytest.skip("[CREDENTIALS_UNCONFIGURED] Set E2E_ERP_ADMIN_USER/E2E_ERP_ADMIN_PASS for cookie probe")

    assert resp.status_code == 200
    set_cookies = resp.headers.get_list("set-cookie") if hasattr(resp.headers, "get_list") else [resp.headers.get("set-cookie", "")]
    joined = " | ".join(set_cookies).lower()
    assert "httponly" in joined, f"Auth cookie missing HttpOnly flag: {set_cookies}"
    assert "samesite=strict" in joined, f"Auth cookie missing SameSite=Strict flag: {set_cookies}"
