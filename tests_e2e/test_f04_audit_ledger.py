"""Feature #4: Immutable Cryptographic Audit Ledger — Tier 1 & Tier 2 E2E Tests."""

from __future__ import annotations

import hashlib
import os
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import psycopg2
import pytest

from harness.clients import DatabaseProbe, E2EConfig, OpaqueHttpClient
from harness.crypto_helpers import canonical_audit_event_string, compute_audit_hmac
from harness.domain_fixtures import GENESIS_HASH, make_audit_event_payload, make_tenant_uuid


def _obtain_os_token(os_client: OpaqueHttpClient, tenant_id: str) -> str:
    env_tok = os.getenv("E2E_BEARER_TOKEN", "").strip()
    if env_tok:
        return env_tok
    resp = os_client.post(
        "/v1/auth/token",
        json={"username": "auditor@college.edu", "role": "PlatformAdmin", "tenant_id": tenant_id},
    )
    if resp.status_code == 501:
        pytest.skip("[DEV_SIGNER_DISABLED] GOVERNANCE OS /v1/auth/token returned 501 and E2E_BEARER_TOKEN is unset")
    assert resp.status_code == 200, f"POST /v1/auth/token failed: {resp.status_code} {resp.text}"
    return resp.json()["token"]


# ---------------------------------------------------------------------------
# Tier 1: Category-Partition Feature Coverage (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier1
@pytest.mark.f4
@pytest.mark.requires_live_os
def test_t1_f4_01_audit_event_ingestion_returns_201_and_hash(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid(f"f4-ingest-{uuid.uuid4().hex[:8]}")
    payload = make_audit_event_payload(
        tenant_id=tenant_id,
        action="EXAM_RESULTS_PUBLISH",
        resource_type="EXAM_SESSION_RESULT",
        payload_before={"status": "DRAFT"},
        payload_after={"status": "PUBLISHED", "moderation_factor": 1.05},
    )

    resp = os_client.post("/api/v1/audit/events", json=payload)
    assert resp.status_code == 201, f"POST /api/v1/audit/events failed: {resp.status_code} {resp.text}"
    body = resp.json()
    assert body.get("status") == "RECORDED"
    assert body.get("event_id") == payload["id"]
    assert isinstance(body.get("hash"), str) and len(body["hash"]) == 64
    assert isinstance(body.get("prev_hash"), str) and len(body["prev_hash"]) == 64


@pytest.mark.tier1
@pytest.mark.f4
@pytest.mark.requires_live_os
def test_t1_f4_02_fresh_tenant_chains_from_genesis_hash_sequentially(
    os_client: OpaqueHttpClient,
    db_probe: DatabaseProbe,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    fresh_tenant = str(uuid.uuid4())
    ev1 = make_audit_event_payload(tenant_id=fresh_tenant, action="EXAM_SEATING_LOCK")
    r1 = os_client.post("/api/v1/audit/events", json=ev1)
    assert r1.status_code == 201, f"First event failed: {r1.status_code} {r1.text}"
    d1 = r1.json()
    assert d1["prev_hash"] == GENESIS_HASH, f"First event must anchor to GENESIS_HASH, got {d1['prev_hash']}"

    ev2 = make_audit_event_payload(tenant_id=fresh_tenant, action="EXAM_RESULTS_PUBLISH")
    r2 = os_client.post("/api/v1/audit/events", json=ev2)
    assert r2.status_code == 201, f"Second event failed: {r2.status_code} {r2.text}"
    d2 = r2.json()
    assert d2["prev_hash"] == d1["hash"], (
        f"Chain broken: ev2.prev_hash={d2['prev_hash']} != ev1.hash={d1['hash']}"
    )

    if db_probe.is_reachable()[0]:
        conn = db_probe.connect()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT last_hash FROM audit.tenant_audit_heads WHERE tenant_id = %s;",
                    (fresh_tenant,),
                )
                row = cur.fetchone()
                if row is not None:
                    assert row[0] == d2["hash"]
        finally:
            conn.close()


@pytest.mark.tier1
@pytest.mark.f4
def test_t1_f4_03_keyed_hmac_sha256_canonical_14_field_digest_matches(
    e2e_config: E2EConfig,
    os_client: OpaqueHttpClient,
) -> None:
    key = e2e_config.audit_hmac_key
    occurred = datetime(2026, 11, 22, 10, 15, 0, 123456, tzinfo=timezone.utc)
    ev = make_audit_event_payload(
        tenant_id=make_tenant_uuid("f4-hmac-canon"),
        action="EXAM_GRADE_MODERATION",
        resource_type="EXAM_SESSION_RESULT",
        actor_id="coe-officer-1",
        actor_ip="192.168.1.105",
        payload_before={"status": "DRAFT", "marks": [70, 80]},
        payload_after={"status": "PUBLISHED", "moderation_factor": 1.05},
    )
    ev["occurred_at"] = occurred

    canonical = canonical_audit_event_string(ev)
    fields = canonical.split("|")
    assert len(fields) == 14, f"Expected 14 canonical fields, got {len(fields)}: {fields}"
    assert fields[0] == f"{len(ev['id'])}:{ev['id']}"
    assert fields[1] == f"{len(ev['tenant_id'])}:{ev['tenant_id']}"
    assert fields[2] == "27:2026-11-22T10:15:00.123456Z"
    assert fields[6] == "21:EXAM_GRADE_MODERATION"
    assert fields[12].startswith("64:") and len(fields[12]) == 67
    assert fields[13].startswith("64:") and len(fields[13]) == 67

    digest_a = compute_audit_hmac(ev, GENESIS_HASH, key)
    # Reordered keys inside JSON payload must produce identical canonical digest
    ev_reordered = dict(ev)
    ev_reordered["payload_after"] = {"moderation_factor": 1.05, "status": "PUBLISHED"}
    digest_b = compute_audit_hmac(ev_reordered, GENESIS_HASH, key)
    assert len(digest_a) == 64
    assert digest_a == digest_b

    # Pipe delimiter-injection across adjacent fields must not collide under %d:%s framing
    ev_pipe_a = dict(ev, actor_id="alice|ADMIN", actor_type="USER")
    ev_pipe_b = dict(ev, actor_id="alice", actor_type="ADMIN|USER")
    assert canonical_audit_event_string(ev_pipe_a) != canonical_audit_event_string(ev_pipe_b)
    assert compute_audit_hmac(ev_pipe_a, GENESIS_HASH, key) != compute_audit_hmac(
        ev_pipe_b, GENESIS_HASH, key
    )

    if e2e_config.live_mode:
        os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))
        live_ev = make_audit_event_payload(tenant_id=str(uuid.uuid4()))
        resp = os_client.post("/api/v1/audit/events", json=live_ev)
        assert resp.status_code == 201
        data = resp.json()
        assert len(data["hash"]) == 64
        if os.getenv("E2E_AUDIT_HMAC_MATCHES_SERVER") == "1":
            assert data["hash"] == compute_audit_hmac(live_ev, data["prev_hash"], key)


@pytest.mark.tier1
@pytest.mark.f4
@pytest.mark.requires_live_os
def test_t1_f4_04_concurrent_audit_writes_produce_unbroken_linear_chain(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    fresh_tenant = str(uuid.uuid4())
    results: list[dict[str, Any]] = []

    def _post_event(idx: int) -> dict[str, Any]:
        payload = make_audit_event_payload(
            tenant_id=fresh_tenant,
            action=f"CONCURRENT_OP_{idx:02d}",
            payload_after={"seq": idx},
        )
        with OpaqueHttpClient(
            base_url=os_client.base_url,
            internal_token=os_client.internal_token,
            live_mode=True,
        ) as cli:
            r = cli.post("/api/v1/audit/events", json=payload)
            assert r.status_code == 201, f"Concurrent write {idx} failed: {r.status_code} {r.text}"
            return r.json()

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(_post_event, range(20)))

    assert len(results) == 20
    prev_to_hash = {r["prev_hash"]: r["hash"] for r in results}
    assert len(prev_to_hash) == 20, "Fork detected: duplicate prev_hash among concurrent audit writes!"
    assert GENESIS_HASH in prev_to_hash, "Chain missing GENESIS_HASH anchor"

    # Walk single-linked chain from GENESIS_HASH through all 20 events
    cur = GENESIS_HASH
    visited: list[str] = []
    for _ in range(20):
        assert cur in prev_to_hash, f"Chain broken at {cur}"
        nxt = prev_to_hash[cur]
        visited.append(nxt)
        cur = nxt
    assert len(set(visited)) == 20


@pytest.mark.tier1
@pytest.mark.f4
@pytest.mark.requires_live_os
def test_t1_f4_05_get_audit_logs_returns_tenant_scoped_hash_chained_entries(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    tenant_id = make_tenant_uuid(f"f4-query-{uuid.uuid4().hex[:8]}")
    ev = make_audit_event_payload(
        tenant_id=tenant_id,
        action="LEDGER_QUERY_CHECK",
        resource_type="EXAM_SESSION_RESULT",
    )
    ingest = os_client.post("/api/v1/audit/events", json=ev)
    assert ingest.status_code == 201

    tok = _obtain_os_token(os_client, tenant_id=tenant_id)
    resp = os_client.with_tokens(bearer_token=tok).get("/v1/audit-logs", params={"limit": 20})
    assert resp.status_code == 200, f"GET /v1/audit-logs failed: {resp.status_code} {resp.text}"
    items = resp.json().get("items") or []
    matched = [row for row in items if row.get("id") == ev["id"]]
    assert len(matched) == 1, f"Expected ingested event {ev['id']} in GET /v1/audit-logs"
    entry = matched[0]
    assert entry.get("action") == "LEDGER_QUERY_CHECK"
    assert entry.get("actor_id") == ev["actor_id"]
    assert len(entry.get("prev_hash", "")) == 64
    assert entry.get("hash") == ingest.json()["hash"]


# ---------------------------------------------------------------------------
# Tier 2: Boundary Value Analysis, Negative & Security Probing (5 tests)
# ---------------------------------------------------------------------------


@pytest.mark.tier2
@pytest.mark.f4
@pytest.mark.requires_live_db
def test_t2_f4_01_tampering_persisted_audit_event_breaks_hmac_and_chain(
    e2e_config: E2EConfig,
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    key = e2e_config.audit_hmac_key
    tenant_id = str(uuid.uuid4())
    ev1 = make_audit_event_payload(
        tenant_id=tenant_id,
        action="GRADE_SUBMIT",
        payload_after={"marks": 85},
    )
    ev1["occurred_at"] = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)
    h1 = compute_audit_hmac(ev1, GENESIS_HASH, key)

    ev2 = make_audit_event_payload(
        tenant_id=tenant_id,
        action="GRADE_PUBLISH",
        payload_after={"published": True},
    )
    ev2["occurred_at"] = datetime(2026, 11, 26, 12, 1, 0, tzinfo=timezone.utc)
    h2 = compute_audit_hmac(ev2, h1, key)

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('audit.audit_events');")
            if cur.fetchone()[0] is None:
                pytest.skip("[LIVE_DB_UNMIGRATED] audit.audit_events table not present")
            db_probe.set_tenant_guc(cur, tenant_id)
            cur.execute(
                """
                INSERT INTO audit.audit_events (
                    id, tenant_id, occurred_at, actor_id, actor_type, actor_ip,
                    action, resource_type, resource_id, resource_namespace,
                    payload_before, payload_after, decision, trace_id, prev_hash, hash
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s);
                """,
                (
                    ev1["id"],
                    tenant_id,
                    ev1["occurred_at"],
                    ev1["actor_id"],
                    ev1["actor_type"],
                    ev1["actor_ip"],
                    ev1["action"],
                    ev1["resource_type"],
                    ev1["resource_id"],
                    ev1["resource_namespace"],
                    '{"status":"DRAFT"}',
                    '{"marks":85}',
                    ev1["decision"],
                    ev1["trace_id"],
                    GENESIS_HASH,
                    h1,
                ),
            )
            cur.execute(
                """
                INSERT INTO audit.audit_events (
                    id, tenant_id, occurred_at, actor_id, actor_type, actor_ip,
                    action, resource_type, resource_id, resource_namespace,
                    payload_before, payload_after, decision, trace_id, prev_hash, hash
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s);
                """,
                (
                    ev2["id"],
                    tenant_id,
                    ev2["occurred_at"],
                    ev2["actor_id"],
                    ev2["actor_type"],
                    ev2["actor_ip"],
                    ev2["action"],
                    ev2["resource_type"],
                    ev2["resource_id"],
                    ev2["resource_namespace"],
                    '{"status":"DRAFT"}',
                    '{"published":true}',
                    ev2["decision"],
                    ev2["trace_id"],
                    h1,
                    h2,
                ),
            )

            # Tamper payload_after on ev1 (superuser simulation) and verify HMAC detection
            cur.execute(
                "UPDATE audit.audit_events SET payload_after = '{\"marks\":95}'::jsonb WHERE id = %s;",
                (ev1["id"],),
            )
            cur.execute(
                """
                SELECT id, tenant_id, occurred_at, actor_id, actor_type, host(actor_ip),
                       action, resource_type, resource_id, resource_namespace,
                       payload_before, payload_after, decision, trace_id, prev_hash, hash
                FROM audit.audit_events
                WHERE id = %s;
                """,
                (ev1["id"],),
            )
            row = cur.fetchone()
            persisted = {
                "id": str(row[0]),
                "tenant_id": str(row[1]),
                "occurred_at": row[2],
                "actor_id": row[3],
                "actor_type": row[4],
                "actor_ip": row[5],
                "action": row[6],
                "resource_type": row[7],
                "resource_id": str(row[8]),
                "resource_namespace": row[9],
                "payload_before": row[10],
                "payload_after": row[11],
                "decision": row[12],
                "trace_id": row[13],
            }
            recomputed = compute_audit_hmac(persisted, row[14], key)
            assert recomputed != row[15], "Tampered payload_after was NOT detected by HMAC verification!"
            # Downstream prev_hash check also detects if attacker attempts to recompute ev1.hash without updating ev2
            assert compute_audit_hmac(ev2, recomputed, key) != h2
    finally:
        conn.rollback()
        conn.close()


@pytest.mark.tier2
@pytest.mark.f4
@pytest.mark.requires_live_db
def test_t2_f4_02_unprivileged_role_update_delete_truncate_denied(
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    conn = db_probe.connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('audit.audit_events');")
            if cur.fetchone()[0] is None:
                pytest.skip("[LIVE_DB_UNMIGRATED] audit.audit_events table not present")
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'governence_app';")
            if cur.fetchone() is None:
                pytest.skip("[LIVE_DB_UNMIGRATED] governence_app role not provisioned")

            for sql in (
                "UPDATE audit.audit_events SET actor_id = 'tampered';",
                "DELETE FROM audit.audit_events;",
                "TRUNCATE TABLE audit.audit_events;",
            ):
                cur.execute("SAVEPOINT sp_audit_mut;")
                cur.execute("SET LOCAL ROLE governence_app;")
                with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                    cur.execute(sql)
                cur.execute("ROLLBACK TO SAVEPOINT sp_audit_mut;")
    finally:
        conn.rollback()
        conn.close()


@pytest.mark.tier2
@pytest.mark.f4
@pytest.mark.requires_live_db
def test_t2_f4_03_production_missing_hmac_key_fails_closed(
    e2e_config: E2EConfig,
    db_probe: DatabaseProbe,
) -> None:
    db_probe.require_db_or_skip()

    # 1. Specification helper refuses empty HMAC key
    ev = make_audit_event_payload()
    with pytest.raises(ValueError, match="must not be empty"):
        compute_audit_hmac(ev, GENESIS_HASH, b"")

    # 2. GOVERNANCE OS database audit writer fails closed with ErrMissingHMACKey in production
    go_exe = e2e_config.os_root / ".tools" / "go" / "bin" / "go.exe"
    cmd_exe = str(go_exe) if go_exe.exists() else "go"
    env = os.environ.copy()
    env["GOVERNENCE_TEST_DB_URL"] = e2e_config.database_url
    proc = subprocess.run(
        [
            cmd_exe,
            "test",
            "-C",
            str(e2e_config.os_root),
            "./internal/database",
            "-run",
            "TestAudit_ProductionFailClosedWithoutHMACKey",
            "-v",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if "skip" in proc.stdout.lower() and proc.returncode == 0:
        pytest.skip("[LIVE_DB_UNMIGRATED] Go database audit test skipped on target DB")
    assert proc.returncode == 0, (
        f"Production ErrMissingHMACKey fail-closed test failed:\n{proc.stdout}\n{proc.stderr}"
    )


@pytest.mark.tier2
@pytest.mark.f4
@pytest.mark.requires_live_os
def test_t2_f4_04_invalid_internal_token_and_missing_required_fields_rejected(
    os_client: OpaqueHttpClient,
) -> None:
    os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))

    valid_payload = make_audit_event_payload()

    # 1. Invalid X-Internal-Token and no Bearer JWT -> 401
    bad_auth = os_client.with_tokens(bearer_token="", internal_token="wrong-internal-token")
    r_401 = bad_auth.post(
        "/api/v1/audit/events",
        headers={"Authorization": ""},
        json=valid_payload,
    )
    assert r_401.status_code == 401, f"Expected 401 for bad X-Internal-Token, got {r_401.status_code}"

    # 2. Missing action -> 400 Bad Request
    no_action = dict(valid_payload)
    no_action.pop("action", None)
    r_no_action = os_client.post("/api/v1/audit/events", json=no_action)
    assert r_no_action.status_code == 400, f"Expected 400 for missing action, got {r_no_action.status_code}"

    # 3. Missing tenant_id -> 400 Bad Request
    no_tenant = dict(valid_payload)
    no_tenant.pop("tenant_id", None)
    r_no_tenant = os_client.post("/api/v1/audit/events", json=no_tenant)
    assert r_no_tenant.status_code == 400, f"Expected 400 for missing tenant_id, got {r_no_tenant.status_code}"


@pytest.mark.tier2
@pytest.mark.f4
def test_t2_f4_05_wrong_hmac_key_cannot_forge_or_verify_audit_chain(
    e2e_config: E2EConfig,
    os_client: OpaqueHttpClient,
) -> None:
    server_key = e2e_config.audit_hmac_key
    attacker_key = b"attacker-guessed-hmac-key-00000!"
    ev = make_audit_event_payload(
        tenant_id=make_tenant_uuid("f4-key-conf"),
        payload_before={"balance": 45000},
        payload_after={"balance": 0},
    )
    legit_hmac = compute_audit_hmac(ev, GENESIS_HASH, server_key)
    attacker_hmac = compute_audit_hmac(ev, GENESIS_HASH, attacker_key)
    unkeyed_sha256 = hashlib.sha256(
        f"{canonical_audit_event_string(ev)}|{GENESIS_HASH}".encode("utf-8")
    ).hexdigest()

    assert legit_hmac != attacker_hmac
    assert legit_hmac != unkeyed_sha256

    if e2e_config.live_mode:
        os_client.require_live_or_skip("GOVERNANCE OS", health_paths=("/v1/health", "/health"))
        live_ev = make_audit_event_payload(tenant_id=str(uuid.uuid4()))
        resp = os_client.post("/api/v1/audit/events", json=live_ev)
        assert resp.status_code == 201
        live_hash = resp.json()["hash"]
        live_prev = resp.json()["prev_hash"]
        assert live_hash != compute_audit_hmac(live_ev, live_prev, attacker_key)
