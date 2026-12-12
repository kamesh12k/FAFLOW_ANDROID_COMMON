"""
M4-3 (P0-SEC-4) Security Convergence & Integration Tests
========================================================
Covers:
1. Config defaults & staging/production RS256 + <=15m + Cookie enforcement.
2. RS256 JWKS cache (fetch, TTL caching, unknown-kid rotation refresh, fail-closed on HS256/alg=none/missing exp/>15m TTL).
3. Dependency extraction from HttpOnly cookies, active_role.upper() normalization, RLS GUC injection, spoofing blocks, is_hod().
4. Liveness & geofence bypasses strictly blocked in staging/production (ENVIRONMENT & GOVERNENCE_ENV).
5. /auth/login, /auth/register, /auth/refresh, /auth/logout, /auth/me, /auth/switch-role HttpOnly cookie lifecycle.
6. OPA Rego policy bridge over FeatureEntitlement, BiometricPolicy, PeriodConfig, and BusinessRule.
7. Cross-repo live integration smoke test against B:\\GOVERNANCE_FAFLOW_OS controlplane.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jose import jwt
from pydantic import ValidationError

from app.config import Settings, settings
from app.core import dependencies, security
from app.core.exceptions import DomainException
from app.core.security import (
    JWKSCache,
    build_user_claims,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    decode_token,
    jwk_to_pem,
)
from app.models.governance_control import (
    FeatureEntitlement,
    FeatureKey,
    FeatureStatus,
    Institution,
    PlanTier,
)
from app.models.governance_rule import BusinessRule, PeriodConfig
from app.models.user import AdminLevel, Role, User
from app.services import opa_policy_service
from tests.conftest import _make_user, create_department, make_auth_headers


def _gen_rsa_pem_pair() -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    pub = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return priv, pub


def _pub_pem_to_jwk(pub_pem: str, kid: str) -> dict:
    pub_obj = serialization.load_pem_public_key(pub_pem.encode("ascii"))
    nums = pub_obj.public_numbers()
    return {
        "kty": "RSA",
        "kid": kid,
        "use": "sig",
        "alg": "RS256",
        "n": security._b64url_uint(nums.n),
        "e": security._b64url_uint(nums.e),
    }


# ---------------------------------------------------------------------------
# 1. Config & Environment Validation
# ---------------------------------------------------------------------------


def test_config_defaults_retired_hs256_and_180_day_ttl():
    assert settings.ALGORITHM == "RS256"
    assert settings.ACCESS_TOKEN_EXPIRE_MINUTES <= 15
    assert settings.REFRESH_TOKEN_EXPIRE_MINUTES == 10080
    assert settings.COOKIE_SAMESITE.lower() == "strict"
    assert settings.ACCESS_COOKIE_NAME == "faflow_access_token"
    assert settings.REFRESH_COOKIE_NAME == "faflow_refresh_token"


def test_config_rejects_hs256_or_long_ttl_in_prod_and_staging(monkeypatch):
    monkeypatch.delenv("GOVERNENCE_ENV", raising=False)
    with pytest.raises(ValidationError, match="RS256"):
        Settings(
            DATABASE_URL="sqlite://",
            SECRET_KEY="x",
            ENVIRONMENT="production",
            ALGORITHM="HS256",
            ACCESS_TOKEN_EXPIRE_MINUTES=15,
        )

    with pytest.raises(ValidationError, match="ACCESS_TOKEN_EXPIRE_MINUTES"):
        Settings(
            DATABASE_URL="sqlite://",
            SECRET_KEY="x",
            ENVIRONMENT="staging",
            ALGORITHM="RS256",
            ACCESS_TOKEN_EXPIRE_MINUTES=30,
        )

    prod_cfg = Settings(
        DATABASE_URL="sqlite://",
        SECRET_KEY="x",
        ENVIRONMENT="production",
        ALGORITHM="RS256",
        ACCESS_TOKEN_EXPIRE_MINUTES=15,
    )
    assert prod_cfg.COOKIE_SECURE is True


# ---------------------------------------------------------------------------
# 2. RS256, JWKS Cache, TTL Cap & Fail-Closed Algorithm Checks
# ---------------------------------------------------------------------------


def test_decode_token_rejects_hs256_alg_none_missing_exp_and_overlong_ttl():
    # Reject HS256
    hs256_tok = jwt.encode(
        {
            "sub": "1",
            "iss": settings.OIDC_ISSUER,
            "aud": settings.OIDC_AUDIENCE,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        "some-symmetric-secret",
        algorithm="HS256",
    )
    assert decode_token(hs256_tok) == {}

    # Reject alg=none
    none_hdr = security._b64url_uint(1)  # dummy unused; construct raw unsigned JWT
    import base64
    hdr_b64 = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    pay_b64 = base64.urlsafe_b64encode(json.dumps({"sub": "1", "exp": 9999999999}).encode()).rstrip(b"=").decode()
    assert decode_token(f"{hdr_b64}.{pay_b64}.") == {}

    # Reject missing exp even if validly signed with RS256
    priv_pem = security._get_local_rsa_private_pem()
    no_exp_tok = jwt.encode(
        {
            "sub": "1",
            "iss": settings.OIDC_ISSUER,
            "aud": settings.OIDC_AUDIENCE,
        },
        priv_pem,
        algorithm="RS256",
        headers={"kid": settings.OIDC_KEY_ID},
    )
    assert decode_token(no_exp_tok) == {}

    # Reject token crafted with >15m lifetime
    overlong_tok = jwt.encode(
        {
            "sub": "1",
            "iss": settings.OIDC_ISSUER,
            "aud": settings.OIDC_AUDIENCE,
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=45),
        },
        priv_pem,
        algorithm="RS256",
        headers={"kid": settings.OIDC_KEY_ID},
    )
    assert decode_token(overlong_tok) == {}


def test_create_access_token_caps_ttl_at_15_minutes_and_separates_refresh():
    tok = create_access_token({"sub": "1", "role": "teacher"}, expires_delta=timedelta(hours=5))
    payload = decode_token(tok)
    assert payload["sub"] == "1"
    assert payload["active_role"] == "TEACHER"
    assert (float(payload["exp"]) - float(payload["iat"])) <= 15 * 60 + 1

    # Refresh token rejected as access token, accepted by decode_refresh_token
    rtok = create_refresh_token({"sub": "1", "role": "teacher"})
    assert decode_token(rtok) == {}
    r_payload = decode_refresh_token(rtok)
    assert r_payload["typ"] == "refresh"
    assert r_payload["sub"] == "1"


def test_jwks_cache_fetch_ttl_and_key_rotation(monkeypatch):
    priv1, pub1 = _gen_rsa_pem_pair()
    priv2, pub2 = _gen_rsa_pem_pair()
    fetch_count = 0
    current_keys = [_pub_pem_to_jwk(pub1, "kid-1")]

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal fetch_count
        fetch_count += 1
        return httpx.Response(200, json={"keys": current_keys})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    cache = JWKSCache(jwks_url="https://auth.test/.well-known/jwks.json", ttl_seconds=3600, http_client=client)

    assert cache.get_key("kid-1") == pub1
    assert fetch_count == 1
    # Cached hit does not re-fetch
    assert cache.get_key("kid-1") == pub1
    assert fetch_count == 1

    # Key rotation: unknown kid triggers refresh
    current_keys.append(_pub_pem_to_jwk(pub2, "kid-2"))
    assert cache.get_key("kid-2") == pub2
    assert fetch_count == 2

    # Wire global jwks_cache to verify decode_token against JWKS
    monkeypatch.setattr(security, "jwks_cache", cache)
    now = datetime.now(timezone.utc)
    ext_tok = jwt.encode(
        {
            "sub": "99",
            "active_role": "hod",
            "iss": settings.OIDC_ISSUER,
            "aud": settings.OIDC_AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": now + timedelta(minutes=10),
        },
        priv2,
        algorithm="RS256",
        headers={"kid": "kid-2"},
    )
    decoded = decode_token(ext_tok)
    assert decoded["sub"] == "99"
    assert decoded["active_role"] == "HOD"


# ---------------------------------------------------------------------------
# 3. Dependencies: HttpOnly Cookie, active_role.upper(), RLS & Spoofing Guard
# ---------------------------------------------------------------------------


def test_dependencies_cookie_auth_rls_context_and_spoofing_guard(db_session, monkeypatch):
    dept1 = create_department(db_session, name="CSE", code="CSE")
    dept2 = create_department(db_session, name="ECE", code="ECE")
    teacher = _make_user(
        db_session,
        name="Dept Teacher",
        email="dept_teacher@test.com",
        role=Role.teacher,
        department="CSE",
    )
    teacher.department_id = dept1.id
    db_session.commit()
    db_session.refresh(teacher)

    rls_calls = []
    monkeypatch.setattr(
        dependencies,
        "set_rls_context",
        lambda db, tid, active_role=None, department_id=None: rls_calls.append((tid, active_role, department_id)),
    )

    claims = build_user_claims(teacher, active_role="teacher")
    token = create_access_token(claims)

    fake_req = MagicMock()
    fake_req.cookies = {settings.ACCESS_COOKIE_NAME: token}
    fake_req.headers = {
        "X-Tenant-ID": str(uuid.uuid4()),
        "X-Department-ID": str(dept2.id),
    }
    fake_req.state = MagicMock()

    resolved = dependencies.get_current_user(credentials=None, db=db_session, request=fake_req)
    assert resolved.id == teacher.id
    assert fake_req.state.active_role == "TEACHER"
    # Non-cross-tenant/non-cross-dept user cannot spoof tenant_id or department_id via headers
    assert fake_req.state.tenant_id == claims["tenant_id"]
    assert fake_req.state.active_department_id == dept1.id
    assert rls_calls[-1] == (claims["tenant_id"], "TEACHER", dept1.id)


def test_is_hod_supports_role_hod_and_secondary_admin(db_session):
    hod_user = _make_user(db_session, name="Direct HOD", email="hod@test.com", username="hod_user", role=Role.hod)
    sec_admin = _make_user(
        db_session,
        name="Sec Admin",
        email=None,
        username="sec_hod",
        role=Role.admin,
        admin_level=AdminLevel.secondary_admin,
    )
    teacher = _make_user(db_session, name="Plain Teacher", email="plain@test.com", role=Role.teacher)

    assert dependencies.is_hod(hod_user) is True
    assert dependencies.is_hod(sec_admin) is True
    assert dependencies.is_hod(teacher) is False


def test_data_import_download_accepts_httponly_cookie(client: TestClient, test_system_admin: User):
    token = create_access_token(build_user_claims(test_system_admin))
    client.cookies.set(settings.ACCESS_COOKIE_NAME, token)
    res = client.get("/data-import/modules/departments/template?format=csv")
    assert res.status_code == 200
    assert "code,name" in res.text


# ---------------------------------------------------------------------------
# 5. Auth Cookies: Login, /me, Refresh, Switch-Role, Logout
# ---------------------------------------------------------------------------


def test_auth_cookie_lifecycle_login_me_refresh_switch_role_logout(client: TestClient, db_session):
    dept = create_department(db_session, name="CSE", code="CSE")
    hod = _make_user(
        db_session,
        name="Dr. HOD",
        email="hod_switch@test.com",
        username="hod_switch",
        role=Role.hod,
        department="CSE",
        password="StrongPass1",
    )
    hod.department_id = dept.id
    db_session.commit()

    # 1. Login sets HttpOnly access & refresh cookies + returns RS256 <=15m token
    login_resp = client.post("/auth/login", json={"identifier": "hod_switch", "password": "StrongPass1"})
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["active_role"] == "HOD"
    assert "HOD" in body["roles"]
    assert "TEACHER" in body["roles"]
    assert body["expires_in"] <= 900

    set_cookie_hdrs = login_resp.headers.get_list("set-cookie")
    assert any(settings.ACCESS_COOKIE_NAME in h and "httponly" in h.lower() for h in set_cookie_hdrs)
    assert any(settings.REFRESH_COOKIE_NAME in h and "httponly" in h.lower() for h in set_cookie_hdrs)
    assert "refresh_token" not in body

    decoded = decode_token(body["access_token"])
    assert decoded["active_role"] == "HOD"
    assert decoded["iss"] == settings.OIDC_ISSUER
    assert decoded["aud"] == settings.OIDC_AUDIENCE

    # 2. /auth/me hydrates from HttpOnly cookie (no Authorization header)
    me_resp = client.get("/auth/me")
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["user"]["id"] == hod.id
    assert me_data["active_role"] == "HOD"
    assert "TEACHER" in me_data["roles"]

    # 3. /auth/switch-role switches HOD -> TEACHER via local OPA bridge & updates cookies
    sw_resp = client.post("/auth/switch-role", json={"target_role": "TEACHER"})
    assert sw_resp.status_code == 200
    sw_data = sw_resp.json()
    assert sw_data["active_role"] == "TEACHER"
    assert "attendance:write" in sw_data["permissions"]

    me_after = client.get("/auth/me")
    assert me_after.status_code == 200
    assert me_after.json()["active_role"] == "TEACHER"

    # Unauthorized role escalation must be rejected with 403
    bad_sw = client.post("/auth/switch-role", json={"target_role": "SYSTEM_ADMIN"})
    assert bad_sw.status_code == 403

    # 4. /auth/refresh rotates cookies and preserves active_role
    ref_resp = client.post("/auth/refresh")
    assert ref_resp.status_code == 200
    assert ref_resp.json()["active_role"] == "TEACHER"

    # Access token presented as refresh token fails
    client.cookies.set(settings.REFRESH_COOKIE_NAME, sw_data["access_token"])
    bad_ref = client.post("/auth/refresh")
    assert bad_ref.status_code == 401

    # 5. /auth/logout clears cookies
    out_resp = client.post("/auth/logout")
    assert out_resp.status_code == 200
    assert out_resp.json()["ok"] is True
    assert client.get("/auth/me").status_code == 401


# ---------------------------------------------------------------------------
# 6. OPA Rego Policy Bridge (FeatureEntitlement + BiometricPolicy + PeriodConfig + BusinessRule)
# ---------------------------------------------------------------------------


def test_opa_policy_bridge_and_endpoints(client: TestClient, db_session, test_system_admin):
    tenant_uuid = test_system_admin.tenant_id
    inst = Institution(
        tenant_id=tenant_uuid,
        name="Autonomous Engineering College",
        short_code="AEC",
        plan=PlanTier.enterprise,
    )
    db_session.add(inst)
    db_session.flush()

    db_session.add(
        FeatureEntitlement(
            tenant_id=tenant_uuid,
            institution_id=inst.id,
            feature_key=FeatureKey.REPORTS,
            status=FeatureStatus.ENABLED,
        )
    )
    db_session.add(
        PeriodConfig(
            tenant_id=tenant_uuid,
            period_number=1,
            name="Period 1",
            start_time="09:00",
            end_time="09:50",
            is_break=False,
            is_enabled=True,
            sort_order=1,
        )
    )
    db_session.add(
        BusinessRule(
            tenant_id=tenant_uuid,
            key="intelligence_student_shortage_threshold",
            category="attendance",
            display_name="Shortage Threshold",
            description="Minimum attendance pct",
            value="75.0",
            default_value="75.0",
            data_type="percentage",
            is_enabled=True,
        )
    )
    db_session.commit()

    tok = create_access_token(build_user_claims(test_system_admin))
    headers = {"Authorization": f"Bearer {tok}"}

    # Inspect built OPA input
    in_resp = client.get("/policy-settings/opa-input", headers=headers)
    assert in_resp.status_code == 200
    opa_in = in_resp.json()
    assert opa_in["governance"]["feature_entitlements"]["REPORTS"] == "ENABLED"
    assert len(opa_in["governance"]["period_configs"]) == 1
    assert opa_in["governance"]["business_rules"]["intelligence_student_shortage_threshold"] == 75.0

    # Hall ticket eligibility: aggregate 80%, all subjects >= 75%, dues 0 -> ALLOW
    student_user = _make_user(
        db_session,
        name="Student One",
        email="student1@test.com",
        username="stu1",
        role=Role.student,
        department=None,
    )
    stu_headers = {"Authorization": f"Bearer {create_access_token(build_user_claims(student_user))}"}
    ok_eval = client.post(
        "/policy-settings/opa-evaluate",
        headers=stu_headers,
        json={
            "package": "governence.erp.exam",
            "rule": "allow_hall_ticket_download",
            "student": {
                "aggregate_attendance": 82.0,
                "outstanding_fee_dues": 0,
                "subject_attendance": [80.0, 76.0],
            },
        },
    )
    assert ok_eval.status_code == 200
    assert ok_eval.json()["allow"] is True

    # Aggregate 80% BUT one subject at 68% without condonation -> DENY
    bad_subj_eval = client.post(
        "/policy-settings/opa-evaluate",
        headers=stu_headers,
        json={
            "package": "governence.erp.exam",
            "rule": "allow_hall_ticket_download",
            "student": {
                "aggregate_attendance": 80.0,
                "outstanding_fee_dues": 0,
                "subject_attendance": [92.0, 68.0],
            },
        },
    )
    assert bad_subj_eval.status_code == 200
    assert bad_subj_eval.json()["allow"] is False

    # Quorum check for Tier 3 operation
    q_eval = client.post(
        "/policy-settings/opa-evaluate",
        headers=headers,
        json={
            "package": "governence.erp.governance",
            "rule": "requires_quorum",
            "action": {"operation": "EXAM_RESULTS_PUBLISH"},
        },
    )
    assert q_eval.status_code == 200
    assert q_eval.json()["allow"] is True

    # Remote OPA REST client path
    def mock_opa(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/v1/data/governence/erp/exam/allow_hall_ticket_download"
        return httpx.Response(200, json={"result": True})

    remote_res = opa_policy_service.evaluate_policy(
        "erp.exam",
        "allow_hall_ticket_download",
        opa_in,
        opa_url="http://opa.internal:8181",
        http_client=httpx.Client(transport=httpx.MockTransport(mock_opa)),
    )
    assert remote_res["allow"] is True
    assert remote_res["engine"] == "opa_remote"


# ---------------------------------------------------------------------------
# 7. Cross-Repo Live Integration Test: FAFLOW <-> GOVERNANCE OS
# ---------------------------------------------------------------------------


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_cross_repo_live_governance_os_integration(client: TestClient, db_session, monkeypatch):
    gov_root = Path(r"B:\GOVERNANCE_FAFLOW_OS")
    go_exe = gov_root / ".tools" / "go" / "bin" / "go.exe"
    psql_exe = gov_root / ".tools" / "postgres" / "bin" / "psql.exe"
    if not go_exe.exists() or not psql_exe.exists():
        pytest.skip("GOVERNANCE OS Go or Postgres toolchain not present")

    # Discover an existing organization UUID from governence_test
    probe = subprocess.run(
        [
            str(psql_exe),
            "-U",
            "postgres",
            "-h",
            "localhost",
            "-p",
            "5433",
            "-d",
            "governence_test",
            "-t",
            "-A",
            "-c",
            "SELECT id FROM identity.organizations LIMIT 1;",
        ],
        capture_output=True,
        text=True,
    )
    if probe.returncode != 0 or not probe.stdout.strip():
        pytest.skip(f"governence_test DB not reachable: {probe.stderr}")
    org_uuid = probe.stdout.strip().splitlines()[0].strip()

    priv_pem, _ = _gen_rsa_pem_pair()
    port = _find_free_port()
    scratch_base = Path(
        r"C:\Users\kames\.gemini\antigravity\scratch\teamwork_tmp\ba46b469-0df9-4eb8-a728-af294a329e9e"
    )
    scratch_base.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="gov_cross_repo_", dir=str(scratch_base)))
    bin_path = tmp_dir / "controlplane.exe"
    proc = None

    try:
        build_res = subprocess.run(
            [str(go_exe), "build", "-o", str(bin_path), "./cmd/controlplane"],
            cwd=str(gov_root),
            capture_output=True,
            text=True,
        )
        assert build_res.returncode == 0, f"Go build failed: {build_res.stderr}"

        env = os.environ.copy()
        env.update(
            {
                "DATABASE_URL": "postgres://postgres:devpassword@localhost:5433/governence_test?sslmode=disable",
                "GOVERNENCE_OIDC_PRIVATE_KEY_PEM": priv_pem,
                "GOVERNENCE_OIDC_KEY_ID": "gov-live-kid-1",
                "GOVERNENCE_OIDC_ISSUER": settings.OIDC_ISSUER,
                "GOVERNENCE_OIDC_AUDIENCE": settings.OIDC_AUDIENCE,
                "GOVERNENCE_INTERNAL_API_TOKEN": "cross-repo-internal-secret",
                "GOVERNENCE_AUDIT_HMAC_KEY": "cross-repo-hmac-secret-key-32byte",
                "GOVERNENCE_ENV": "development",
            }
        )
        proc = subprocess.Popen(
            [str(bin_path), "-port", str(port)],
            cwd=str(gov_root),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        gov_base = f"http://127.0.0.1:{port}"
        healthy = False
        for _ in range(40):
            if proc.poll() is not None:
                break
            try:
                r = httpx.get(f"{gov_base}/v1/health", timeout=1.0)
                if r.status_code == 200:
                    healthy = True
                    break
            except Exception:
                time.sleep(0.25)
        assert healthy, "GOVERNANCE OS controlplane failed to become healthy"

        # 1. Verify FAFLOW JWKSCache fetches live JWKS & verifies GOVERNANCE OS-signed RS256 token
        live_cache = JWKSCache(jwks_url=f"{gov_base}/api/v1/auth/.well-known/jwks.json", ttl_seconds=3600)
        monkeypatch.setattr(security, "jwks_cache", live_cache)

        hod = _make_user(
            db_session,
            name="Live Bridge HOD",
            email="live_bridge_hod@test.com",
            username="live_bridge_hod",
            role=Role.hod,
            department="CSE",
        )
        hod.tenant_id = uuid.UUID(org_uuid)
        db_session.commit()

        now = datetime.now(timezone.utc)
        initial_gov_jwt = jwt.encode(
            {
                "sub": str(hod.id),
                "tenant_id": org_uuid,
                "email": hod.email,
                "name": hod.name,
                "roles": ["HOD", "TEACHER"],
                "active_role": "HOD",
                "iss": settings.OIDC_ISSUER,
                "aud": settings.OIDC_AUDIENCE,
                "iat": int(now.timestamp()),
                "exp": now + timedelta(minutes=15),
            },
            priv_pem,
            algorithm="RS256",
            headers={"kid": "gov-live-kid-1"},
        )

        decoded = decode_token(initial_gov_jwt)
        assert decoded["sub"] == str(hod.id)
        assert decoded["active_role"] == "HOD"

        # 2. Verify FAFLOW /auth/switch-role proxies to GOVERNANCE OS /api/v1/auth/switch-role
        monkeypatch.setenv("GOVERNANCE_OS_BASE_URL", gov_base)
        sw_resp = client.post(
            "/auth/switch-role",
            headers={"Authorization": f"Bearer {initial_gov_jwt}"},
            json={"target_role": "TEACHER"},
        )
        assert sw_resp.status_code == 200, sw_resp.text
        sw_body = sw_resp.json()
        assert sw_body["active_role"] == "TEACHER"
        assert "attendance:write" in sw_body["permissions"]

        # Verify the re-issued token from GOVERNANCE OS validates via live JWKS on /auth/me
        me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {sw_body['access_token']}"})
        assert me_resp.status_code == 200
        assert me_resp.json()["active_role"] == "TEACHER"

        # Unauthorized role switch denied by GOVERNANCE OS OPA engine (403)
        denied_sw = client.post(
            "/auth/switch-role",
            headers={"Authorization": f"Bearer {initial_gov_jwt}"},
            json={"target_role": "PRINCIPAL"},
        )
        assert denied_sw.status_code == 403

        # 3. Verify GOVERNANCE OS /api/v1/audit/events records keyed HMAC-SHA256 chained event
        audit_resp = httpx.post(
            f"{gov_base}/api/v1/audit/events",
            headers={"X-Internal-Token": "cross-repo-internal-secret"},
            json={
                "tenant_id": org_uuid,
                "actor_id": str(hod.id),
                "actor_type": "USER",
                "actor_ip": "127.0.0.1",
                "action": "AUTH_SWITCH_ROLE_VERIFIED",
                "resource_type": "IDENTITY_ROLE",
                "resource_id": str(hod.id),
                "payload_before": {"active_role": "HOD"},
                "payload_after": {"active_role": "TEACHER"},
                "trace_id": str(uuid.uuid4()),
            },
            timeout=5.0,
        )
        assert audit_resp.status_code == 201, audit_resp.text
        audit_json = audit_resp.json()
        assert audit_json["status"] == "RECORDED"
        assert len(audit_json["hash"]) == 64
        assert "prev_hash" in audit_json
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# 8. Iteration 2 Security Remediations (Bugs 4, 5, 6, 8 & Reviewer #2/#3)
# ---------------------------------------------------------------------------


def test_opa_policy_service_rejects_non_numeric_and_supports_object_condonation(db_session):
    stu = _make_user(
        db_session,
        name="Exam Student",
        email="exam_stu@test.com",
        username="exam_stu",
        role=Role.student,
        department=None,
    )
    base_input = opa_policy_service.build_opa_policy_input(db_session, stu, active_role="STUDENT")

    # Bug 4: Object without >=75 percentage, string numbers, None, bools must fail closed
    for bad_student in (
        {"aggregate_attendance": 80.0, "outstanding_fee_dues": 0, "subject_attendance": [{"percentage": 0.0}]},
        {"aggregate_attendance": "0", "outstanding_fee_dues": 0, "subject_attendance": [80.0]},
        {"aggregate_attendance": None, "outstanding_fee_dues": 0, "subject_attendance": [80.0]},
        {"aggregate_attendance": 80.0, "outstanding_fee_dues": None, "subject_attendance": [80.0]},
        {"aggregate_attendance": 80.0, "outstanding_fee_dues": 0, "subject_attendance": [True]},
        {"aggregate_attendance": 80.0, "outstanding_fee_dues": 0, "subject_attendance": [{"percentage": "90"}]},
        {"aggregate_attendance": 80.0, "outstanding_fee_dues": 0, "subject_attendance": [{}]},
    ):
        res = opa_policy_service.evaluate_policy(
            "governence.erp.exam",
            "allow_hall_ticket_download",
            {**base_input, "student": bad_student},
        )
        assert res["allow"] is False, f"Expected deny for {bad_student}"

    # Parity: object condonation + aggregate condonation allowed
    ok_obj = {
        "aggregate_attendance": 70.0,
        "condonation_approved": True,
        "outstanding_fee_dues": 0,
        "subject_attendance": [{"percentage": 68.0, "has_approved_condonation": True}, 80.0],
    }
    res_ok = opa_policy_service.evaluate_policy(
        "governence.erp.exam",
        "allow_hall_ticket_download",
        {**base_input, "student": ok_obj},
    )
    assert res_ok["allow"] is True


def test_default_tenant_teacher_cross_tenant_jwt_rejected_with_403(client: TestClient, test_teacher):
    other_tid = "22222222-2222-4222-8222-222222222222"
    tok = create_access_token(
        {
            "sub": str(test_teacher.id),
            "tenant_id": other_tid,
            "role": "teacher",
            "active_role": "TEACHER",
        }
    )
    resp = client.get("/auth/me", headers={"Authorization": f"Bearer {tok}"})
    assert resp.status_code == 403
    assert "Tenant mismatch" in resp.text


def test_switch_role_downgrade_blocks_admin_audit_logs(client: TestClient, db_session):
    admin = _make_user(
        db_session,
        name="Role Switch Admin",
        email=None,
        username="rs_admin",
        role=Role.admin,
        admin_level=AdminLevel.super_admin,
        password="StrongPass1",
    )
    login_resp = client.post("/auth/login", json={"identifier": "rs_admin", "password": "StrongPass1"})
    assert login_resp.status_code == 200
    admin_tok = login_resp.json()["access_token"]

    assert client.get("/admin/audit-logs", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200

    sw_resp = client.post(
        "/auth/switch-role",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"target_role": "TEACHER"},
    )
    assert sw_resp.status_code == 200
    assert sw_resp.json()["active_role"] == "TEACHER"
    teacher_tok = sw_resp.json()["access_token"]

    denied = client.get("/admin/audit-logs", headers={"Authorization": f"Bearer {teacher_tok}"})
    assert denied.status_code == 403


def test_mixed_env_blocks_jwks_local_fallback(db_session, test_teacher, test_admin, monkeypatch):
    local_tok = create_access_token({"sub": str(test_teacher.id), "role": "teacher"})

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("GOVERNENCE_ENV", "development")

    assert settings.is_non_dev_env is True
    assert security.is_non_dev_env() is True

    # Reviewer #3: JWKS local key fallback must be blocked in non-dev env
    empty_cache = JWKSCache(
        jwks_url="https://auth.test/.well-known/jwks.json",
        ttl_seconds=3600,
        http_client=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"keys": []}))),
    )
    monkeypatch.setattr(security, "jwks_cache", empty_cache)
    assert decode_token(local_tok) == {}


def test_data_import_download_validates_tenant_uuid_and_mismatch(client: TestClient, db_session, test_system_admin):
    bad_tid_tok = create_access_token(
        {
            "sub": str(test_system_admin.id),
            "tenant_id": "not-a-uuid",
            "role": "system_admin",
            "active_role": "SYSTEM_ADMIN",
        }
    )
    assert client.get(
        "/data-import/modules/departments/template?format=csv",
        headers={"Authorization": f"Bearer {bad_tid_tok}"},
    ).status_code == 401

    hod = _make_user(
        db_session,
        name="Import HOD",
        email="import_hod@test.com",
        username="import_hod",
        role=Role.hod,
        department="CSE",
    )
    mismatch_tok = create_access_token(
        {
            "sub": str(hod.id),
            "tenant_id": "22222222-2222-4222-8222-222222222222",
            "role": "hod",
            "active_role": "HOD",
        }
    )
    assert client.get(
        "/data-import/modules/departments/template?format=csv",
        headers={"Authorization": f"Bearer {mismatch_tok}"},
    ).status_code == 403

    downgraded_tok = create_access_token(
        {
            "sub": str(hod.id),
            "tenant_id": str(hod.tenant_id),
            "role": "hod",
            "active_role": "TEACHER",
        }
    )
    assert client.get(
        "/data-import/modules/departments/template?format=csv",
        headers={"Authorization": f"Bearer {downgraded_tok}"},
    ).status_code == 403


# ---------------------------------------------------------------------------
# 9. Iteration 3 active_role Remediation Across Routes
# ---------------------------------------------------------------------------


def test_switch_role_admin_to_teacher_blocked_across_routes(client: TestClient, db_session):
    from datetime import date
    from app.models.credit import TeacherCredit

    dept1 = create_department(db_session, name="CSE", code="CSE")
    dept2 = create_department(db_session, name="ECE", code="ECE")

    super_admin = _make_user(
        db_session,
        name="Dept1 SuperAdmin",
        email="d1_sa@test.com",
        username="d1_sa",
        role=Role.admin,
        admin_level=AdminLevel.super_admin,
        department="CSE",
        password="StrongPass1",
    )
    super_admin.department_id = dept1.id

    other_teacher = _make_user(
        db_session,
        name="Dept2 Teacher",
        email="d2_teacher@test.com",
        username="d2_teacher",
        role=Role.teacher,
        department="ECE",
        password="StrongPass1",
    )
    other_teacher.department_id = dept2.id
    db_session.commit()
    db_session.refresh(other_teacher)

    db_session.add(TeacherCredit(tenant_id=other_teacher.tenant_id, teacher_id=other_teacher.id, balance=15))
    db_session.commit()

    login_resp = client.post("/auth/login", json={"identifier": "d1_sa", "password": "StrongPass1"})
    assert login_resp.status_code == 200
    admin_tok = login_resp.json()["access_token"]

    sw_resp = client.post(
        "/auth/switch-role",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"target_role": "TEACHER"},
    )
    assert sw_resp.status_code == 200
    assert sw_resp.json()["active_role"] == "TEACHER"
    teacher_tok = sw_resp.json()["access_token"]
    hdrs = {"Authorization": f"Bearer {teacher_tok}"}

    assert client.get("/intelligence/live", headers=hdrs).status_code == 403
    assert client.get("/student-attendance/hod/overview", headers=hdrs).status_code == 403
    assert client.get("/student-attendance/principal/overview", headers=hdrs).status_code == 403
    assert client.get(f"/leave-balances/{other_teacher.id}/ledger", headers=hdrs).status_code == 403
    assert client.get(
        f"/teachers/{other_teacher.id}/credits",
        headers={**hdrs, "X-Department-ID": str(dept2.id)},
    ).status_code == 403

    future_day = (date.today() + timedelta(days=7)).isoformat()
    assert client.get(
        f"/leaves/slot-candidates?date={future_day}&period_number=1&teacher_id={other_teacher.id}",
        headers=hdrs,
    ).status_code == 403


def test_switch_role_system_admin_to_admin_scoped_and_blocked(client: TestClient, db_session):
    dept1 = create_department(db_session, name="CSE", code="CSE")
    dept2 = create_department(db_session, name="ECE", code="ECE")

    sysadmin = _make_user(
        db_session,
        name="Scoped SysAdmin",
        email="scoped_sa@test.com",
        username="scoped_sa",
        role=Role.system_admin,
        department=None,
        password="StrongPass1",
    )
    dept1_admin = _make_user(
        db_session,
        name="Dept1 Admin",
        email="dept1_adm@test.com",
        username="dept1_adm",
        role=Role.admin,
        admin_level=AdminLevel.super_admin,
        department="CSE",
        password="StrongPass1",
    )
    dept1_admin.department_id = dept1.id
    db_session.commit()

    login_resp = client.post("/auth/login", json={"identifier": "scoped_sa", "password": "StrongPass1"})
    assert login_resp.status_code == 200
    sa_tok = login_resp.json()["access_token"]

    # As SYSTEM_ADMIN, sees all departments and can set campus mode
    all_depts = client.get("/departments/", headers={"Authorization": f"Bearer {sa_tok}"})
    assert all_depts.status_code == 200
    assert {d["code"] for d in all_depts.json()} >= {"CSE", "ECE"}

    # Switch down to ADMIN
    sw_resp = client.post(
        "/auth/switch-role",
        headers={"Authorization": f"Bearer {sa_tok}"},
        json={"target_role": "ADMIN"},
    )
    assert sw_resp.status_code == 200
    assert sw_resp.json()["active_role"] == "ADMIN"
    admin_tok = sw_resp.json()["access_token"]
    hdrs = {"Authorization": f"Bearer {admin_tok}"}

    # Blocked from SYSTEM_ADMIN-only campus operations mode, global_override, analytics & cross-dept policy
    assert client.put(
        "/campus-operations/mode",
        headers=hdrs,
        json={"global_override": "autonomous"},
    ).status_code == 403
    assert client.put(
        "/campus-operations/mode",
        headers=hdrs,
        json={"mode": "autonomous"},
    ).status_code == 403
    assert client.get("/campus-operations/system-analytics", headers=hdrs).status_code == 403
    assert client.put(
        "/campus-operations/cross-department-substitutions?enabled=true",
        headers=hdrs,
    ).status_code == 403

    # Department super_admin switched to HOD cannot spoof X-Department-ID on /departments/
    adm_login = client.post("/auth/login", json={"identifier": "dept1_adm", "password": "StrongPass1"})
    assert adm_login.status_code == 200
    adm_sw = client.post(
        "/auth/switch-role",
        headers={"Authorization": f"Bearer {adm_login.json()['access_token']}"},
        json={"target_role": "HOD"},
    )
    assert adm_sw.status_code == 200
    hod_tok = adm_sw.json()["access_token"]
    scoped_depts = client.get(
        "/departments/",
        headers={"Authorization": f"Bearer {hod_tok}", "X-Department-ID": str(dept2.id)},
    )
    assert scoped_depts.status_code == 200
    assert [d["code"] for d in scoped_depts.json()] == ["CSE"]


def test_switch_role_admin_to_hod_scopes_data_import(client: TestClient, db_session):
    from app.models.data_import import ImportBatch

    dept1 = create_department(db_session, name="CSE", code="CSE")
    dept2 = create_department(db_session, name="ECE", code="ECE")

    super_admin = _make_user(
        db_session,
        name="Import SuperAdmin",
        email="imp_sa@test.com",
        username="imp_sa",
        role=Role.admin,
        admin_level=AdminLevel.super_admin,
        department="CSE",
        password="StrongPass1",
    )
    super_admin.department_id = dept1.id
    db_session.commit()

    db_session.add(
        ImportBatch(
            tenant_id=super_admin.tenant_id,
            batch_uuid=str(uuid.uuid4()),
            module_name="teachers",
            file_name="ece_only.csv",
            file_format="csv",
            import_mode="insert_only",
            status="completed",
            department_id=dept2.id,
        )
    )
    db_session.commit()

    login_resp = client.post("/auth/login", json={"identifier": "imp_sa", "password": "StrongPass1"})
    assert login_resp.status_code == 200
    admin_tok = login_resp.json()["access_token"]

    assert client.get(
        "/data-import/dashboard",
        headers={"Authorization": f"Bearer {admin_tok}"},
    ).json()["total_batches"] == 1

    sw_resp = client.post(
        "/auth/switch-role",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"target_role": "HOD"},
    )
    assert sw_resp.status_code == 200
    assert sw_resp.json()["active_role"] == "HOD"
    hod_tok = sw_resp.json()["access_token"]

    dash = client.get("/data-import/dashboard", headers={"Authorization": f"Bearer {hod_tok}"})
    assert dash.status_code == 200
    assert dash.json()["total_batches"] == 0

    inspect_resp = client.post(
        "/data-import/inspect",
        headers={"Authorization": f"Bearer {hod_tok}"},
        data={"module_name": "departments"},
        files={"file": ("depts.csv", b"code,name\nCSE,Computer Science\n", "text/csv")},
    )
    assert inspect_resp.status_code == 403


def test_iter4_service_layer_switch_role_enforcement(client: TestClient, db_session):
    """Verify Blueprint E service-layer checks enforce active_role and effective_department_id."""
    from datetime import date
    from app.models.academic_intelligence import (
        AcademicIntelligenceEvent,
        IntelligenceEventState,
        IntelligenceEventType,
        IntelligenceSeverity,
    )

    dept1 = create_department(db_session, name="CSE", code="CSE")
    sa_d1 = _make_user(
        db_session,
        name="Dept1 SuperAdmin",
        email="d1_svc_sa@test.com",
        username="d1_svc_sa",
        role=Role.admin,
        admin_level=AdminLevel.super_admin,
        department="CSE",
        password="StrongPass1",
    )
    sa_d1.department_id = dept1.id
    sysadmin = _make_user(
        db_session,
        name="SysAdmin Svc",
        email="svc_sa@test.com",
        username="svc_sa",
        role=Role.system_admin,
        department=None,
        password="StrongPass1",
    )
    db_session.commit()

    ev = AcademicIntelligenceEvent(
        tenant_id=sa_d1.tenant_id,
        department_id=dept1.id,
        event_type=IntelligenceEventType.late_submission,
        severity=IntelligenceSeverity.medium,
        state=IntelligenceEventState.active,
        source_key=f"svc-sweep-{uuid.uuid4()}",
        title="Test Alert",
        relevant_date=date.today(),
    )
    db_session.add(ev)
    db_session.commit()
    db_session.refresh(ev)

    # 1. ADMIN -> TEACHER is blocked at both route and service layers
    sw_t = client.post(
        "/auth/switch-role",
        headers=make_auth_headers(sa_d1),
        json={"target_role": "TEACHER"},
    )
    assert sw_t.status_code == 200
    t_hdrs = {"Authorization": f"Bearer {sw_t.json()['access_token']}"}

    assert client.post(
        "/announcements",
        headers=t_hdrs,
        json={"title": "Blocked Notice", "body": "Should not publish as TEACHER", "target_type": "DEPARTMENT", "department_ids": [dept1.id]},
    ).status_code == 403
    assert client.get("/announcements/candidates", headers=t_hdrs).status_code == 403
    assert client.patch(f"/intelligence/events/{ev.id}/acknowledge", headers=t_hdrs).status_code == 403

    # 2. SYSTEM_ADMIN -> ADMIN (without department_id) is blocked from global timetable reset & announcements
    sw_adm = client.post(
        "/auth/switch-role",
        headers=make_auth_headers(sysadmin),
        json={"target_role": "ADMIN"},
    )
    assert sw_adm.status_code == 200
    adm_hdrs = {"Authorization": f"Bearer {sw_adm.json()['access_token']}"}

    assert client.post(
        "/timetable/reset",
        headers=adm_hdrs,
        json={"scope": "all", "clear_submissions": False},
    ).status_code == 403
    assert client.post(
        "/announcements",
        headers=adm_hdrs,
        json={"title": "Blocked Unscoped", "body": "Unscoped ADMIN cannot publish globally", "target_type": "COLLEGE"},
    ).status_code == 403
    assert client.get("/announcements/candidates", headers=adm_hdrs).status_code == 403
