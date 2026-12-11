"""Harness self-checks and strict opaque-box AST import guard."""

from __future__ import annotations

import ast
import http.server
import json
import socket
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from jose import JWTError

from harness.clients import OpaqueHttpClient
from harness.crypto_helpers import (
    Ed25519Helper,
    RS256TestIssuer,
    _digest_payload,
    _marshal_go_canonical_json,
    compute_audit_hmac,
    wcag_contrast_ratio,
)
from harness.domain_fixtures import GENESIS_HASH, make_audit_event_payload, make_tenant_uuid

FORBIDDEN_IMPORT_PREFIXES = (
    "backend",
    "app",
    "sqlalchemy",
    "models",
    "services",
    "routes",
    "jwt",
    "pytest_asyncio",
    "jsonschema",
    "psycopg",
)


class _EchoHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:
        if self.path == "/health":
            body = json.dumps({"status": "ok"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == "/set-cookie":
            body = json.dumps({"cookie": "issued"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Set-Cookie", "e2e_session=abc123; Path=/; HttpOnly")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        payload = {
            "method": "GET",
            "path": self.path,
            "authorization": self.headers.get("Authorization"),
            "internal_token": self.headers.get("X-Internal-Token"),
            "cookie": self.headers.get("Cookie"),
        }
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        status = 403 if self.path == "/forbidden" else 201
        payload = {
            "method": "POST",
            "path": self.path,
            "authorization": self.headers.get("Authorization"),
            "internal_token": self.headers.get("X-Internal-Token"),
            "body": json.loads(raw.decode("utf-8")),
        }
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _start_echo_server() -> tuple[http.server.HTTPServer, str]:
    server = http.server.HTTPServer(("127.0.0.1", 0), _EchoHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


def _get_closed_localhost_url() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


@pytest.mark.selfcheck
def test_opaque_http_client_echo_cookies_headers_and_dual_mode() -> None:
    server, base_url = _start_echo_server()
    try:
        with OpaqueHttpClient(
            base_url=base_url,
            bearer_token="tok-abc",
            internal_token="int-xyz",
            live_mode=True,
        ) as client:
            client.require_live_or_skip("EchoService", health_paths=("/health",))

            r_cookie = client.get("/set-cookie")
            assert r_cookie.status_code == 200

            r_echo = client.get("/echo")
            assert r_echo.status_code == 200
            data = r_echo.json()
            assert data["authorization"] == "Bearer tok-abc"
            assert data["internal_token"] == "int-xyz"
            assert "e2e_session=abc123" in (data["cookie"] or "")

            r_post = client.post("/items", json={"x": 42})
            assert r_post.status_code == 201
            assert r_post.json()["body"] == {"x": 42}

            r_forbid = client.post("/forbidden", json={"action": "deny"})
            assert r_forbid.status_code == 403

        # Offline mode skips cleanly instead of false-passing
        with OpaqueHttpClient(base_url=base_url, live_mode=False) as offline_client:
            with pytest.raises(pytest.skip.Exception, match="LIVE_SERVER_REQUIRED"):
                offline_client.require_live_or_skip("EchoService")

        # Live mode fails loudly when target is unreachable
        closed_url = _get_closed_localhost_url()
        with OpaqueHttpClient(base_url=closed_url, timeout=0.5, live_mode=True) as dead_client:
            with pytest.raises(pytest.fail.Exception, match="LIVE_SERVER_UNREACHABLE"):
                dead_client.require_live_or_skip("DeadService")
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.selfcheck
def test_rs256_issuer_jwks_verification_and_alg_confusion_rejection(
    rs256_issuer: RS256TestIssuer,
) -> None:
    jwks = rs256_issuer.jwks()
    assert len(jwks["keys"]) == 1
    key_entry = jwks["keys"][0]
    assert key_entry["kty"] == "RSA"
    assert key_entry["alg"] == "RS256"
    assert key_entry["kid"] == rs256_issuer.kid
    assert key_entry["n"] and key_entry["e"]

    claims = {
        "sub": "user-123",
        "tenant_id": make_tenant_uuid("selfcheck"),
        "roles": ["TEACHER", "EXAM_SUPERINTENDENT"],
        "active_role": "TEACHER",
    }
    token = rs256_issuer.issue_token(claims, ttl_seconds=600)
    verified = rs256_issuer.verify_token(token, use_jwks=True)
    assert verified["sub"] == "user-123"
    assert verified["active_role"] == "TEACHER"

    # Algorithm confusion (HS256 signed with RSA public PEM) must be rejected
    forged_hs256 = rs256_issuer.forge_hs256_with_public_pem(claims)
    with pytest.raises(JWTError):
        rs256_issuer.verify_token(forged_hs256, use_jwks=False)

    # Expired token must be rejected
    expired = rs256_issuer.issue_token(claims, ttl_seconds=-10)
    with pytest.raises(JWTError):
        rs256_issuer.verify_token(expired, use_jwks=True)


@pytest.mark.selfcheck
def test_ed25519_instruction_signing_and_tamper_rejection(
    ed25519_helper: Ed25519Helper,
) -> None:
    node_id = str(uuid.uuid4())
    envelope = ed25519_helper.sign_instruction_envelope(
        node_id=node_id,
        capability="agent.ping",
        parameters={"timeout_ms": 500, "region": "main"},
        expires_at_unix=int(time.time()) + 120,
    )
    assert Ed25519Helper.verify_instruction_envelope(
        envelope, ed25519_helper.public_key_bytes
    )

    # Wrong key fails
    other_helper = Ed25519Helper.generate()
    assert not Ed25519Helper.verify_instruction_envelope(
        envelope, other_helper.public_key_bytes
    )

    # Tampered parameter fails parameter_hash check
    tampered_param = json.loads(json.dumps(envelope))
    tampered_param["instruction"]["parameters"]["timeout_ms"] = 9999
    assert not Ed25519Helper.verify_instruction_envelope(
        tampered_param, ed25519_helper.public_key_bytes
    )

    # Tampered node_id fails signature verification
    tampered_node = json.loads(json.dumps(envelope))
    tampered_node["instruction"]["node_id"] = str(uuid.uuid4())
    assert not Ed25519Helper.verify_instruction_envelope(
        tampered_node, ed25519_helper.public_key_bytes
    )


@pytest.mark.selfcheck
def test_compute_audit_hmac_deterministic_and_full_payload_sensitive() -> None:
    key = b"super-secret-audit-hmac-key-32b!"
    ev = make_audit_event_payload(
        payload_before={"status": "DRAFT", "count": 10},
        payload_after={"status": "PUBLISHED", "count": 10},
    )
    digest1 = compute_audit_hmac(ev, GENESIS_HASH, key)
    digest2 = compute_audit_hmac(dict(ev), GENESIS_HASH, key)
    assert len(digest1) == 64
    assert digest1 == digest2

    # Key order in nested JSON must remain canonical
    reordered = dict(ev)
    reordered["payload_after"] = {"count": 10, "status": "PUBLISHED"}
    assert compute_audit_hmac(reordered, GENESIS_HASH, key) == digest1

    # Mutating any payload or metadata field must change the HMAC
    mutated_payload = dict(ev)
    mutated_payload["payload_after"] = {"status": "PUBLISHED", "count": 11}
    assert compute_audit_hmac(mutated_payload, GENESIS_HASH, key) != digest1

    mutated_actor = dict(ev)
    mutated_actor["actor_id"] = "tampered-actor"
    assert compute_audit_hmac(mutated_actor, GENESIS_HASH, key) != digest1

    mutated_prev = compute_audit_hmac(ev, "a" * 64, key)
    assert mutated_prev != digest1

    # Pipe delimiter-injection across adjacent fields must remain distinct under %d:%s framing
    ev_pipe_a = dict(ev, actor_id="alice|ADMIN", actor_type="USER")
    ev_pipe_b = dict(ev, actor_id="alice", actor_type="ADMIN|USER")
    assert compute_audit_hmac(ev_pipe_a, GENESIS_HASH, key) != compute_audit_hmac(
        ev_pipe_b, GENESIS_HASH, key
    )

    wrong_key = compute_audit_hmac(ev, GENESIS_HASH, b"wrong-key")
    assert wrong_key != digest1

    # Go encoding/json.Marshal HTML & U+2028/U+2029 canonical escaping parity
    html_obj = {"expr": "a < b & c > d", "k<1>": "x&y"}
    assert _marshal_go_canonical_json(html_obj) == (
        b'{"expr":"a \\u003c b \\u0026 c \\u003e d","k\\u003c1\\u003e":"x\\u0026y"}'
    )
    assert _digest_payload(html_obj) == _digest_payload(json.dumps(html_obj))
    sep_obj = {"sep": "line\u2028para\u2029end"}
    assert _marshal_go_canonical_json(sep_obj) == (
        b'{"sep":"line\\u2028para\\u2029end"}'
    )
    assert _digest_payload(sep_obj) == _digest_payload(json.dumps(sep_obj, ensure_ascii=False))

    with pytest.raises(ValueError, match="must not be empty"):
        compute_audit_hmac(ev, GENESIS_HASH, b"")


@pytest.mark.selfcheck
def test_wcag_contrast_ratio_known_benchmarks() -> None:
    assert wcag_contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0, abs=0.01)
    assert wcag_contrast_ratio("#FFFFFF", "#FFFFFF") == pytest.approx(1.0, abs=0.01)
    assert wcag_contrast_ratio("#777777", "#FFFFFF") < 4.5
    assert wcag_contrast_ratio("#767676", "#FFFFFF") >= 4.5


@pytest.mark.selfcheck
def test_ast_guard_zero_internal_or_forbidden_imports() -> None:
    root = Path(__file__).resolve().parent
    py_files = sorted(root.rglob("*.py"))
    assert len(py_files) >= 5

    violations: list[str] = []
    for path in py_files:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top in FORBIDDEN_IMPORT_PREFIXES or alias.name.startswith("backend.app"):
                        violations.append(
                            f"{path.relative_to(root)}:{node.lineno}: import {alias.name}"
                        )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                top = mod.split(".")[0] if mod else ""
                if top in FORBIDDEN_IMPORT_PREFIXES or mod.startswith("backend.app"):
                    violations.append(
                        f"{path.relative_to(root)}:{node.lineno}: from {mod} import ..."
                    )

    assert not violations, "Opaque-box import violation(s) detected:\n" + "\n".join(violations)
