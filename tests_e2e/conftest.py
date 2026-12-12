"""Shared opaque-box E2E pytest fixtures isolated from backend/tests/conftest.py."""

from __future__ import annotations

from typing import Iterator

import pytest

from harness.clients import DatabaseProbe, E2EConfig, OpaqueHttpClient
from harness.crypto_helpers import Ed25519Helper, RS256TestIssuer


@pytest.fixture(scope="session")
def e2e_config() -> E2EConfig:
    """Session-scoped environment configuration."""
    return E2EConfig.from_env()


@pytest.fixture(scope="function")
def erp_client(e2e_config: E2EConfig) -> Iterator[OpaqueHttpClient]:
    """Opaque HTTP client targeting FAFLOW ERP backend."""
    client = OpaqueHttpClient(
        base_url=e2e_config.erp_url,
        internal_token=e2e_config.internal_token,
        live_mode=e2e_config.live_mode,
    )
    try:
        yield client
    finally:
        client.close()


@pytest.fixture(scope="function")
def os_client(e2e_config: E2EConfig) -> Iterator[OpaqueHttpClient]:
    """Opaque HTTP client targeting GOVERNANCE OS control plane."""
    client = OpaqueHttpClient(
        base_url=e2e_config.os_url,
        internal_token=e2e_config.internal_token,
        live_mode=e2e_config.live_mode,
    )
    try:
        yield client
    finally:
        client.close()


@pytest.fixture(scope="session")
def db_probe(e2e_config: E2EConfig) -> DatabaseProbe:
    """PostgreSQL psycopg2 probe for RLS and migration verification."""
    return DatabaseProbe(
        dsn=e2e_config.database_url,
        live_mode=e2e_config.live_mode,
    )


@pytest.fixture(scope="session")
def rs256_issuer() -> RS256TestIssuer:
    """Session-scoped ephemeral RS256 OIDC keypair & token issuer."""
    return RS256TestIssuer()


@pytest.fixture(scope="session")
def ed25519_helper() -> Ed25519Helper:
    """Session-scoped ephemeral Ed25519 signer/verifier."""
    return Ed25519Helper.generate()
