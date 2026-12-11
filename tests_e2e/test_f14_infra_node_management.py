"""Feature #14: GUI Infrastructure & Node Management — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import pytest

from harness.clients import E2EConfig, OpaqueHttpClient
from harness.crypto_helpers import Ed25519Helper
from harness.domain_fixtures import make_diagnostic_payload, make_tenant_uuid


def _run_go_test(cfg: E2EConfig, pkg: str, test_pattern: str) -> None:
    go_exe = cfg.os_root / ".tools" / "go" / "bin" / "go.exe"
    cmd_exe = str(go_exe) if go_exe.exists() else "go"
    proc = subprocess.run(
        [
            cmd_exe,
            "test",
            "-C",
            str(cfg.os_root),
            "-count=1",
            pkg,
            "-run",
            test_pattern,
            "-v",
        ],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert proc.returncode == 0, (
        f"Go verification failed in {pkg} ({test_pattern}):\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


def _obtain_os_token(
    os_client: OpaqueHttpClient,
    *,
    role: str = "InfraAdmin",
    tenant_id: str | None = None,
    username: str = "infra-admin@college.edu",
    allow_env_override: bool = True,
    fallback_env: str = "E2E_BEARER_TOKEN",
) -> str:
    if allow_env_override:
        env_tok = os.getenv(fallback_env, "").strip()
        if env_tok:
            return env_tok
    tid = tenant_id or make_tenant_uuid("f14-infra")
    resp = os_client.post(
        "/v1/auth/token",
        json={"username": username, "role": role, "tenant_id": tid},
    )
    if resp.status_code == 501:
        env_tok = os.getenv(fallback_env, "").strip()
        if env_tok:
            return env_tok
        pytest.skip(
            f"[DEV_SIGNER_DISABLED] GOVERNANCE OS /v1/auth/token returned 501 and {fallback_env} is unset"
        )
    assert resp.status_code == 200, f"POST /v1/auth/token failed: {resp.status_code} {resp.text}"
    return resp.json()["token"]


def _login_erp(
    erp_client: OpaqueHttpClient,
    *,
    user_env: str = "E2E_ERP_SYSADMIN_USER",
    pass_env: str = "E2E_ERP_SYSADMIN_PASS",
    default_user: str = "sysadmin",
    default_pass: str = "sysadmin",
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


def _register_test_node(
    os_client: OpaqueHttpClient,
    admin_client: OpaqueHttpClient,
    *,
    hostname_prefix: str = "edge-f14",
) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    hostname = f"{hostname_prefix}-{suffix}"
    bt_resp = admin_client.post(
        "/v1/bootstrap-tokens",
        json={
            "namespace": "default",
            "expected_hostname": hostname,
            "ttl_seconds": 600,
        },
    )
    assert bt_resp.status_code == 201, (
        f"POST /v1/bootstrap-tokens failed: {bt_resp.status_code} {bt_resp.text}"
    )
    bt_body = bt_resp.json()
    raw_bootstrap_token = bt_body["token"]

    reg_resp = os_client.post(
        "/v1/agent/register",
        json={
            "bootstrap_token": raw_bootstrap_token,
            "hostname": hostname,
            "primary_ipv4": "10.40.10.25",
            "primary_mac": f"52:54:00:{suffix[:2]}:{suffix[2:4]}:{suffix[4:6]}",
            "arch": "x86_64",
            "cpu_cores": 8,
            "memory_bytes": 17179869184,
        },
    )
    assert reg_resp.status_code == 200, (
        f"POST /v1/agent/register failed: {reg_resp.status_code} {reg_resp.text}"
    )
    reg_body = reg_resp.json()
    return {
        "hostname": hostname,
        "node_id": reg_body["node_id"],
        "agent_id": reg_body["agent_id"],
        "agent_token": reg_body["token"],
    }


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f14
@pytest.mark.requires_live_os
def test_t1_f14_01_bootstrap_agent_registration_telemetry_and_runtimes(
    os_client: OpaqueHttpClient,
) -> None:
    """T1-F14-01: Bootstrap token -> agent register -> telemetry samples & runtime snapshot -> metrics & runtimes."""
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid(f"f14-boot-{uuid.uuid4().hex[:6]}")
    admin_tok = _obtain_os_token(os_client, role="InfraAdmin", tenant_id=tenant_id)
    admin = os_client.with_tokens(bearer_token=admin_tok)

    # 1. Bootstrap token -> 201 Created
    suffix = uuid.uuid4().hex[:8]
    hostname = f"edge-f14-node-{suffix}"
    bt_resp = admin.post(
        "/v1/bootstrap-tokens",
        json={
            "namespace": "default",
            "expected_hostname": hostname,
            "ttl_seconds": 900,
        },
    )
    assert bt_resp.status_code == 201, f"POST /v1/bootstrap-tokens failed: {bt_resp.status_code} {bt_resp.text}"
    bt_body = bt_resp.json()
    assert bt_body.get("id") and bt_body.get("token") and bt_body.get("expires_at")
    assert bt_body.get("expected_hostname") == hostname

    # 2. Agent registration -> 200 OK
    reg_resp = os_client.post(
        "/v1/agent/register",
        json={
            "bootstrap_token": bt_body["token"],
            "hostname": hostname,
            "primary_ipv4": "10.40.20.15",
            "primary_mac": f"52:54:00:{suffix[:2]}:{suffix[2:4]}:{suffix[4:6]}",
            "arch": "x86_64",
            "cpu_cores": 8,
            "memory_bytes": 17179869184,
        },
    )
    assert reg_resp.status_code == 200, f"POST /v1/agent/register failed: {reg_resp.status_code} {reg_resp.text}"
    reg_body = reg_resp.json()
    node_id = reg_body["node_id"]
    agent_token = reg_body["token"]
    assert reg_body.get("agent_id")
    assert agent_token.startswith("agt-")

    # Bootstrap token must be single-use
    replay_reg = os_client.post(
        "/v1/agent/register",
        json={
            "bootstrap_token": bt_body["token"],
            "hostname": hostname,
            "primary_ipv4": "10.40.20.16",
            "primary_mac": "52:54:00:aa:bb:cc",
        },
    )
    assert replay_reg.status_code == 401

    agent_client = os_client.with_tokens(bearer_token=agent_token)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 3. Telemetry samples -> 201/200
    tel_resp = agent_client.post(
        "/v1/telemetry/samples",
        json={
            "node_id": node_id,
            "samples": [
                {
                    "node_id": node_id,
                    "sampled_at": now_iso,
                    "metric_name": "cpu.usage_percent",
                    "value": 42.5,
                    "unit": "percent",
                    "dimensions": {"core": "all"},
                },
                {
                    "node_id": node_id,
                    "sampled_at": now_iso,
                    "metric_name": "memory.used_percent",
                    "value": 61.25,
                    "unit": "percent",
                },
            ],
        },
    )
    assert tel_resp.status_code in (200, 201), (
        f"POST /v1/telemetry/samples failed: {tel_resp.status_code} {tel_resp.text}"
    )
    assert tel_resp.json().get("accepted") == 2

    # 4. Container runtime & hypervisor snapshot -> 201/200
    rt_resp = agent_client.post(
        "/v1/inventory/runtimes/snapshot",
        json={
            "node_id": node_id,
            "observed_at": now_iso,
            "hypervisor": {
                "type": "kvm",
                "state": "active",
                "kvm_present": True,
                "nested_virt": False,
                "hardware_flags": ["vmx"],
                "libvirt_active": True,
            },
            "container_runtimes": [
                {
                    "type": "containerd",
                    "status": "running",
                    "version": "1.7.13",
                    "socket_path": "/run/containerd/containerd.sock",
                    "cgroup_driver": "systemd",
                }
            ],
        },
    )
    assert rt_resp.status_code in (200, 201), (
        f"POST /v1/inventory/runtimes/snapshot failed: {rt_resp.status_code} {rt_resp.text}"
    )

    # 5. Verify GET /v1/nodes/{id}/metrics and GET /v1/nodes/{id}/runtimes
    metrics_resp = admin.get(f"/v1/nodes/{node_id}/metrics", params={"range": "1h"})
    assert metrics_resp.status_code == 200, (
        f"GET /v1/nodes/{{id}}/metrics failed: {metrics_resp.status_code} {metrics_resp.text}"
    )
    metrics_body = metrics_resp.json()
    assert metrics_body.get("node_id") == node_id
    series_names = {s.get("metric_name") for s in metrics_body.get("series") or []}
    assert "cpu.usage_percent" in series_names
    assert "memory.used_percent" in series_names

    runtimes_resp = admin.get(f"/v1/nodes/{node_id}/runtimes")
    assert runtimes_resp.status_code == 200, (
        f"GET /v1/nodes/{{id}}/runtimes failed: {runtimes_resp.status_code} {runtimes_resp.text}"
    )
    runtimes_body = runtimes_resp.json()
    assert runtimes_body.get("node_id") == node_id
    assert runtimes_body.get("hypervisor", {}).get("type") == "kvm"
    container_types = {cr.get("type") for cr in runtimes_body.get("container_runtimes") or []}
    assert "containerd" in container_types


@pytest.mark.tier1
@pytest.mark.f14
def test_t1_f14_02_ed25519_signed_agent_ping_envelope_and_execution(
    e2e_config: E2EConfig,
    ed25519_helper: Ed25519Helper,
    os_client: OpaqueHttpClient,
) -> None:
    """T1-F14-02: Ed25519 signed agent.ping instruction envelope verifies and executes ExecutePing."""
    node_id = str(uuid.uuid4())
    envelope = ed25519_helper.sign_instruction_envelope(
        node_id=node_id,
        capability="agent.ping",
        parameters={"echo": "hello-governence"},
        expires_at_unix=int(time.time()) + 300,
    )
    assert Ed25519Helper.verify_instruction_envelope(
        envelope, ed25519_helper.public_key_bytes
    )

    _run_go_test(
        e2e_config,
        "./internal/instruction",
        "TestInstruction_SigningAndVerification|TestInstruction_PingExecution",
    )

    if e2e_config.live_mode:
        os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))
        pk_resp = os_client.get("/v1/agent/public-key")
        assert pk_resp.status_code == 200, f"GET /v1/agent/public-key failed: {pk_resp.status_code}"
        pub_hex = pk_resp.json().get("public_key", "")
        assert len(pub_hex) == 64


@pytest.mark.tier1
@pytest.mark.f14
@pytest.mark.requires_live_os
def test_t1_f14_03_allowlisted_diagnostic_persisted_and_audited(
    os_client: OpaqueHttpClient,
) -> None:
    """T1-F14-03: Public target diagnostic returns DiagnosticResult, persists history, and emits audit event."""
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid(f"f14-diag-{uuid.uuid4().hex[:6]}")
    admin_tok = _obtain_os_token(os_client, role="InfraAdmin", tenant_id=tenant_id)
    admin = os_client.with_tokens(bearer_token=admin_tok)
    node_info = _register_test_node(os_client, admin, hostname_prefix="edge-f14-diag")
    node_id = node_info["node_id"]

    payload = make_diagnostic_payload(
        tool="dns-query",
        target="example.com",
        parameters={"record_type": "A"},
    )
    diag_resp = admin.post(f"/v1/nodes/{node_id}/diagnose", json=payload)
    assert diag_resp.status_code == 200, (
        f"POST /v1/nodes/{{id}}/diagnose failed: {diag_resp.status_code} {diag_resp.text}"
    )
    diag_body = diag_resp.json()
    assert diag_body.get("id")
    assert diag_body.get("tool") == "dns-query"
    assert diag_body.get("target") == "example.com"
    assert diag_body.get("status") != "BLOCKED", (
        f"Allowlisted public diagnostic unexpectedly BLOCKED: {diag_body}"
    )

    hist_resp = admin.get(f"/v1/nodes/{node_id}/diagnostics/history")
    assert hist_resp.status_code == 200, (
        f"GET /v1/nodes/{{id}}/diagnostics/history failed: {hist_resp.status_code} {hist_resp.text}"
    )
    history = hist_resp.json()
    assert any(item.get("id") == diag_body["id"] for item in history), (
        f"Diagnostic run {diag_body['id']} missing from diagnostics/history"
    )

    audit_resp = admin.get("/v1/audit-logs", params={"limit": 30})
    assert audit_resp.status_code == 200
    items = audit_resp.json().get("items") or []
    assert any(
        ev.get("action") == "network.diagnose" and ev.get("resource_id") == node_id
        for ev in items
    ), f"Expected network.diagnose audit event for node {node_id}"


@pytest.mark.tier1
@pytest.mark.f14
@pytest.mark.requires_live_os
def test_t1_f14_04_two_person_quorum_approval_succeeds_for_distinct_admins(
    os_client: OpaqueHttpClient,
) -> None:
    """T1-F14-04: Admin 1 proposes approval -> PENDING_APPROVAL; Admin 2 (!= proposer) approves -> APPROVED."""
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid(f"f14-quorum-{uuid.uuid4().hex[:6]}")
    proposer_tok = _obtain_os_token(
        os_client,
        role="InfraAdmin",
        tenant_id=tenant_id,
        username=f"admin-proposer-{uuid.uuid4().hex[:6]}@college.edu",
        allow_env_override=False,
        fallback_env="E2E_BEARER_TOKEN",
    )
    approver_tok = _obtain_os_token(
        os_client,
        role="InfraAdmin",
        tenant_id=tenant_id,
        username=f"admin-approver-{uuid.uuid4().hex[:6]}@college.edu",
        allow_env_override=False,
        fallback_env="E2E_BEARER_TOKEN_2",
    )

    proposer = os_client.with_tokens(bearer_token=proposer_tok)
    approver = os_client.with_tokens(bearer_token=approver_tok)

    create_resp = proposer.post(
        "/api/v1/governance/approvals",
        json={
            "operation_type": "NODE_REMEDIATE",
            "resource_kind": "NODE",
            "action": "RESTART",
            "risk_tier": "Tier 3",
            "parameters": {"graceful": True},
            "justification": "E2E F14 two-person quorum test",
        },
    )
    assert create_resp.status_code == 202, (
        f"POST /api/v1/governance/approvals failed: {create_resp.status_code} {create_resp.text}"
    )
    created = create_resp.json()
    approval_id = created.get("approval_id") or created.get("id")
    assert approval_id
    assert created.get("approval_status") == "PENDING_APPROVAL"

    approve_resp = approver.post(
        f"/api/v1/governance/approvals/{approval_id}/approve",
        json={},
    )
    assert approve_resp.status_code == 200, (
        f"POST /api/v1/governance/approvals/{{id}}/approve failed: {approve_resp.status_code} {approve_resp.text}"
    )
    approved = approve_resp.json()
    assert approved.get("approval_status") == "APPROVED"
    assert approved.get("approver_id") != approved.get("proposer_id")

    get_resp = approver.get(f"/api/v1/governance/approvals/{approval_id}")
    assert get_resp.status_code == 200
    assert get_resp.json().get("approval_status") == "APPROVED"


@pytest.mark.tier1
@pytest.mark.f14
@pytest.mark.requires_live_os
def test_t1_f14_05_network_interface_dry_run_preview_and_live_apply(
    os_client: OpaqueHttpClient,
) -> None:
    """T1-F14-05: POST /v1/nodes/{id}/network/interfaces dry_run=true previews without mutation; dry_run=false applies."""
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid(f"f14-netcfg-{uuid.uuid4().hex[:6]}")
    admin_tok = _obtain_os_token(os_client, role="InfraAdmin", tenant_id=tenant_id)
    admin = os_client.with_tokens(bearer_token=admin_tok)
    node_info = _register_test_node(os_client, admin, hostname_prefix="edge-f14-net")
    node_id = node_info["node_id"]

    iface_payload = {
        "interface_name": "eth1",
        "ipv4_mode": "static",
        "ipv4_address": "10.50.0.10",
        "ipv4_netmask": "255.255.255.0",
        "ipv4_gateway": "10.50.0.1",
        "ipv6_mode": "disabled",
        "mtu": 1500,
        "dry_run": True,
    }

    # 1. Dry-run preview -> 200 OK without mutating persisted config
    dry_resp = admin.post(f"/v1/nodes/{node_id}/network/interfaces", json=iface_payload)
    assert dry_resp.status_code == 200, (
        f"Dry-run POST /v1/nodes/{{id}}/network/interfaces failed: {dry_resp.status_code} {dry_resp.text}"
    )
    dry_body = dry_resp.json()
    assert dry_body.get("valid") is True
    assert dry_body.get("blast_radius") in ("LOW", "MEDIUM", "HIGH", "CRITICAL")
    assert len(dry_body.get("generated_commands") or []) > 0

    cfg_before = admin.get(f"/v1/nodes/{node_id}/network/config")
    assert cfg_before.status_code == 200
    ifaces_before = cfg_before.json().get("interfaces") or []
    assert not any(i.get("interface_name") == "eth1" for i in ifaces_before), (
        "dry_run=true unexpectedly mutated persisted network config!"
    )

    # 2. Live apply (dry_run=false) -> 200 OK APPLIED
    apply_payload = dict(iface_payload, dry_run=False)
    apply_resp = admin.post(f"/v1/nodes/{node_id}/network/interfaces", json=apply_payload)
    assert apply_resp.status_code == 200, (
        f"Apply POST /v1/nodes/{{id}}/network/interfaces failed: {apply_resp.status_code} {apply_resp.text}"
    )
    apply_body = apply_resp.json()
    assert apply_body.get("status") == "APPLIED"
    assert apply_body.get("config", {}).get("interface_name") == "eth1"
    assert apply_body.get("config", {}).get("status") == "APPLIED"
    assert apply_body.get("preview", {}).get("valid") is True

    cfg_after = admin.get(f"/v1/nodes/{node_id}/network/config")
    assert cfg_after.status_code == 200
    ifaces_after = cfg_after.json().get("interfaces") or []
    assert any(i.get("interface_name") == "eth1" and i.get("status") == "APPLIED" for i in ifaces_after)

    # 3. Invalid config -> 422 Unprocessable Entity
    bad_resp = admin.post(
        f"/v1/nodes/{node_id}/network/interfaces",
        json={"interface_name": "", "ipv4_mode": "invalid", "mtu": 10, "dry_run": True},
    )
    assert bad_resp.status_code == 422


# ---------------------------------------------------------------------------
# Tier 2: Boundary Value Analysis, Negative & Security Probing (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f14
def test_t2_f14_01_ssrf_metadata_rfc1918_loopback_link_local_blocked(
    e2e_config: E2EConfig,
    os_client: OpaqueHttpClient,
) -> None:
    """T2-F14-01: Cloud metadata, RFC1918, loopback, link-local, and DNS-rebinding targets return BLOCKED."""
    _run_go_test(
        e2e_config,
        "./internal/network",
        "TestDiagnosticEngine_SafetyAndAllowlist|TestDiagnosticEngine_ActorRateLimitingAndCIDRBlocking|TestDiagnosticEngine_P0SEC3_Hardening",
    )

    if e2e_config.live_mode:
        os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))
        tenant_id = make_tenant_uuid(f"f14-ssrf-{uuid.uuid4().hex[:6]}")
        admin_tok = _obtain_os_token(os_client, role="InfraAdmin", tenant_id=tenant_id)
        admin = os_client.with_tokens(bearer_token=admin_tok)
        node_info = _register_test_node(os_client, admin, hostname_prefix="edge-f14-ssrf")
        node_id = node_info["node_id"]

        ssrf_targets = (
            "169.254.169.254",
            "metadata.google.internal",
            "100.100.100.200",
            "10.0.0.1",
            "172.16.0.5",
            "192.168.1.1",
            "127.0.0.1",
            "::1",
            "169.254.1.1",
            "fe80::1",
        )
        for target in ssrf_targets:
            resp = admin.post(
                f"/v1/nodes/{node_id}/diagnose",
                json=make_diagnostic_payload(tool="ping", target=target),
            )
            assert resp.status_code in (200, 403), (
                f"Unexpected status {resp.status_code} for SSRF target {target}: {resp.text}"
            )
            if resp.status_code == 200:
                assert resp.json().get("status") == "BLOCKED", (
                    f"SSRF target {target} was NOT blocked: {resp.json()}"
                )


@pytest.mark.tier2
@pytest.mark.f14
def test_t2_f14_02_diagnostics_per_actor_rate_limit_blocks_11th_probe(
    e2e_config: E2EConfig,
    os_client: OpaqueHttpClient,
) -> None:
    """T2-F14-02: Diagnostic probes exceeding 10/min per actor are BLOCKED/429."""
    _run_go_test(
        e2e_config,
        "./internal/network",
        "TestDiagnosticEngine_ActorRateLimitingAndCIDRBlocking|TestDiagnosticEngine_P0SEC3_Hardening",
    )

    if e2e_config.live_mode:
        os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))
        tenant_id = make_tenant_uuid(f"f14-rl-{uuid.uuid4().hex[:6]}")
        admin_tok = _obtain_os_token(
            os_client,
            role="InfraAdmin",
            tenant_id=tenant_id,
            username=f"diag-rl-{uuid.uuid4().hex[:6]}@college.edu",
            allow_env_override=False,
        )
        admin = os_client.with_tokens(bearer_token=admin_tok)
        node_info = _register_test_node(os_client, admin, hostname_prefix="edge-f14-rl")
        node_id = node_info["node_id"]

        blocked = False
        for _ in range(12):
            resp = admin.post(
                f"/v1/nodes/{node_id}/diagnose",
                json=make_diagnostic_payload(
                    tool="dns-query",
                    target="example.com",
                    parameters={"record_type": "A"},
                ),
            )
            if resp.status_code == 429:
                blocked = True
                break
            assert resp.status_code == 200, f"Unexpected status {resp.status_code}: {resp.text}"
            body = resp.json()
            if body.get("status") == "BLOCKED" and "rate limit" in (body.get("error_message") or "").lower():
                blocked = True
                break
        assert blocked, "Expected per-actor diagnostic rate limit (10/min) to block by 12th probe"


@pytest.mark.tier2
@pytest.mark.f14
@pytest.mark.requires_live_os
def test_t2_f14_03_two_person_self_approval_and_already_decided_rejected(
    os_client: OpaqueHttpClient,
) -> None:
    """T2-F14-03: Self-approval returns 403 RFC7807; approving already-decided or expired request returns 400."""
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid(f"f14-selfapp-{uuid.uuid4().hex[:6]}")
    proposer_tok = _obtain_os_token(
        os_client,
        role="InfraAdmin",
        tenant_id=tenant_id,
        username=f"proposer-{uuid.uuid4().hex[:6]}@college.edu",
        allow_env_override=False,
        fallback_env="E2E_BEARER_TOKEN",
    )
    approver_tok = _obtain_os_token(
        os_client,
        role="InfraAdmin",
        tenant_id=tenant_id,
        username=f"approver-{uuid.uuid4().hex[:6]}@college.edu",
        allow_env_override=False,
        fallback_env="E2E_BEARER_TOKEN_2",
    )
    proposer = os_client.with_tokens(bearer_token=proposer_tok)
    approver = os_client.with_tokens(bearer_token=approver_tok)

    # 1. Create pending approval and attempt self-approval -> 403
    create_resp = proposer.post(
        "/api/v1/governance/approvals",
        json={
            "operation_type": "NODE_REMEDIATE",
            "resource_kind": "NODE",
            "action": "RESTART",
            "risk_tier": "Tier 3",
            "justification": "E2E F14 self-approval negative test",
        },
    )
    assert create_resp.status_code == 202, f"Create approval failed: {create_resp.status_code} {create_resp.text}"
    approval_id = create_resp.json().get("approval_id") or create_resp.json().get("id")

    self_resp = proposer.post(f"/api/v1/governance/approvals/{approval_id}/approve", json={})
    assert self_resp.status_code == 403, (
        f"Expected 403 ErrSelfApprovalForbidden, got {self_resp.status_code}: {self_resp.text}"
    )
    assert self_resp.json().get("type") == "https://governence.io/errors/self-approval-forbidden"

    # 2. Approve once cleanly as Admin 2 -> 200, then re-approve -> 400 Bad Request
    ok_resp = approver.post(f"/api/v1/governance/approvals/{approval_id}/approve", json={})
    assert ok_resp.status_code == 200
    reapprove_resp = approver.post(f"/api/v1/governance/approvals/{approval_id}/approve", json={})
    assert reapprove_resp.status_code == 400, (
        f"Expected 400 for already-decided approval, got {reapprove_resp.status_code}: {reapprove_resp.text}"
    )

    # 3. Expired approval request -> 400 Bad Request on approve
    expired_create = proposer.post(
        "/api/v1/governance/approvals",
        json={
            "operation_type": "NODE_REMEDIATE",
            "resource_kind": "NODE",
            "action": "RESTART",
            "risk_tier": "Tier 3",
            "justification": "E2E F14 expired approval negative test",
            "expires_at": "2020-01-01T00:00:00Z",
        },
    )
    assert expired_create.status_code == 202
    expired_id = expired_create.json().get("approval_id") or expired_create.json().get("id")
    expired_approve = approver.post(f"/api/v1/governance/approvals/{expired_id}/approve", json={})
    assert expired_approve.status_code == 400, (
        f"Expected 400 for expired approval, got {expired_approve.status_code}: {expired_approve.text}"
    )


@pytest.mark.tier2
@pytest.mark.f14
def test_t2_f14_04_instruction_nonce_replay_expiry_horizon_tamper_and_cap(
    e2e_config: E2EConfig,
    ed25519_helper: Ed25519Helper,
) -> None:
    """T2-F14-04: Nonce replay, expiry, >15m horizon, param/node/sig tamper, and 10,000 capacity bound."""
    node_id = str(uuid.uuid4())
    envelope = ed25519_helper.sign_instruction_envelope(
        node_id=node_id,
        capability="agent.ping",
        parameters={"timeout_ms": 250},
        expires_at_unix=int(time.time()) + 300,
    )
    assert Ed25519Helper.verify_instruction_envelope(envelope, ed25519_helper.public_key_bytes)

    # Parameter tamper -> ParameterHash mismatch
    tampered_params = json.loads(json.dumps(envelope))
    tampered_params["instruction"]["parameters"]["timeout_ms"] = 9999
    assert not Ed25519Helper.verify_instruction_envelope(
        tampered_params, ed25519_helper.public_key_bytes
    )

    # Misbound node_id -> Ed25519 signature invalid
    tampered_node = json.loads(json.dumps(envelope))
    tampered_node["instruction"]["node_id"] = str(uuid.uuid4())
    assert not Ed25519Helper.verify_instruction_envelope(
        tampered_node, ed25519_helper.public_key_bytes
    )

    # Capability tamper -> Ed25519 signature invalid
    tampered_cap = json.loads(json.dumps(envelope))
    tampered_cap["instruction"]["capability"] = "node.shutdown"
    assert not Ed25519Helper.verify_instruction_envelope(
        tampered_cap, ed25519_helper.public_key_bytes
    )

    # Wrong public key -> rejected
    other_key = Ed25519Helper.generate().public_key_bytes
    assert not Ed25519Helper.verify_instruction_envelope(envelope, other_key)

    # Go instruction verifier enforces ErrReplayedNonce, ErrExpired, ErrNonceHorizonExceeded,
    # ErrParamHashMismatch, ErrMisboundHost, ErrInvalidSignature, and 10,000 capacity bound.
    _run_go_test(
        e2e_config,
        "./internal/instruction",
        "TestInstruction_SigningAndVerification|TestInstruction_BoundedLimitsAndHorizon|TestInstruction_Default10000CapacityBound",
    )


@pytest.mark.tier2
@pytest.mark.f14
@pytest.mark.requires_live_os
@pytest.mark.requires_live_erp
def test_t2_f14_05_no_terminal_exposure_max_bytes_and_backup_tamper_rejected(
    os_client: OpaqueHttpClient,
    erp_client: OpaqueHttpClient,
) -> None:
    """T2-F14-05: No shell/SSH endpoints (404), >2MB MaxBytes rejected, and tampered backup import/restore rejected."""
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))
    erp_client.require_live_or_skip("FAFLOW ERP", health_paths=("/health",))

    tenant_id = make_tenant_uuid(f"f14-sec-{uuid.uuid4().hex[:6]}")
    admin_tok = _obtain_os_token(os_client, role="PlatformAdmin", tenant_id=tenant_id)
    os_admin = os_client.with_tokens(bearer_token=admin_tok)

    # 1. No unrestricted terminal / SSH execution endpoints exist
    for non_v1_path in ("/terminal", "/shell", "/ssh", "/exec"):
        r_non = os_admin.get(non_v1_path)
        assert r_non.status_code == 404, (
            f"Unexpected terminal path {non_v1_path} returned {r_non.status_code}"
        )
    for v1_path in ("/v1/shell", "/v1/ssh", "/v1/exec"):
        r_v1 = os_admin.post(v1_path, json={"command": "id"})
        assert r_v1.status_code in (403, 404), (
            f"Unexpected response on {v1_path}: {r_v1.status_code} {r_v1.text}"
        )

    # 2. MaxBytesMiddleware rejects >2MB payloads (2,097,152 bytes)
    oversized_body = json.dumps({"action": "BIG_PAYLOAD", "blob": "A" * (2 * 1024 * 1024 + 4096)})
    r_big = os_admin.post(
        "/api/v1/audit/events",
        content=oversized_body.encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert r_big.status_code in (400, 413), (
        f"Expected 400/413 for >2MB payload under MaxBytesMiddleware, got {r_big.status_code}"
    )

    # 3. Tampered / malformed backup import and unconfirmed/invalid restore rejected on FAFLOW ERP
    erp_sysadmin = _login_erp(erp_client)
    bad_import = erp_sysadmin.post(
        "/admin/backups/import",
        files={"file": ("tampered_backup.json", b'{"_meta":{"backup_format":"evil"},"data":{}}', "application/json")},
    )
    assert bad_import.status_code in (400, 422), (
        f"Expected 400/422 for tampered backup import, got {bad_import.status_code}: {bad_import.text}"
    )

    not_json_import = erp_sysadmin.post(
        "/admin/backups/import",
        files={"file": ("corrupt.json", b"{not-valid-json", "application/json")},
    )
    assert not_json_import.status_code in (400, 422)

    bad_confirm_restore = erp_sysadmin.post(
        f"/admin/backups/{uuid.uuid4()}/restore",
        json={"confirmation_text": "skip validation"},
    )
    assert bad_confirm_restore.status_code == 422

    missing_restore = erp_sysadmin.post(
        f"/admin/backups/{uuid.uuid4()}/restore",
        json={"confirmation_text": "I understand that the current data will be replaced"},
    )
    assert missing_restore.status_code in (400, 404, 422)
