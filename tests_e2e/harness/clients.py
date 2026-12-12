"""Opaque-box HTTP and PostgreSQL probe clients for E2E verification."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import httpx
import psycopg2
import pytest


@dataclass(frozen=True)
class E2EConfig:
    """Environment-driven E2E execution configuration."""

    live_mode: bool = False
    erp_url: str = "http://127.0.0.1:8000"
    os_url: str = "http://127.0.0.1:8080"
    database_url: str = "postgresql://postgres@localhost:5433/governence_test"
    internal_token: str = "dev-internal-token"
    web_url: str = "http://127.0.0.1:5173"
    console_url: str = "http://127.0.0.1:3000"
    audit_hmac_key: bytes = b"e2e-test-audit-hmac-key-32-bytes!"
    repo_root: Path = field(default_factory=lambda: Path(r"B:\FAFLOW_UNIFIED"))
    os_root: Path = field(default_factory=lambda: Path(r"B:\GOVERNANCE_FAFLOW_OS"))

    @classmethod
    def from_env(cls) -> "E2EConfig":
        live_raw = os.getenv("FAFLOW_E2E_LIVE", "").strip().lower()
        live_mode = live_raw in {"1", "true", "yes"}
        db_url = (
            os.getenv("E2E_DATABASE_URL")
            or os.getenv("FAFLOW_E2E_DATABASE_URL")
            or "postgresql://postgres@localhost:5433/governence_test"
        )
        hmac_raw = os.getenv("E2E_AUDIT_HMAC_KEY", "e2e-test-audit-hmac-key-32-bytes!")
        return cls(
            live_mode=live_mode,
            erp_url=os.getenv("FAFLOW_ERP_URL", "http://127.0.0.1:8000").rstrip("/"),
            os_url=os.getenv("GOVERNANCE_OS_URL", "http://127.0.0.1:8080").rstrip("/"),
            database_url=db_url,
            internal_token=os.getenv("E2E_INTERNAL_TOKEN", "dev-internal-token"),
            web_url=os.getenv("FAFLOW_WEB_URL", "http://127.0.0.1:5173").rstrip("/"),
            console_url=os.getenv("GOVERNANCE_CONSOLE_URL", "http://127.0.0.1:3000").rstrip("/"),
            audit_hmac_key=hmac_raw.encode("utf-8"),
            repo_root=Path(os.getenv("FAFLOW_UNIFIED_ROOT", r"B:\FAFLOW_UNIFIED")),
            os_root=Path(os.getenv("GOVERNANCE_OS_ROOT", r"B:\GOVERNANCE_FAFLOW_OS")),
        )


class OpaqueHttpClient:
    """Synchronous opaque-box HTTP client wrapping httpx.Client with cookie jar & tokens."""

    def __init__(
        self,
        base_url: str,
        timeout: float = 10.0,
        bearer_token: Optional[str] = None,
        internal_token: Optional[str] = None,
        live_mode: bool = False,
        default_headers: Optional[dict[str, str]] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.bearer_token = bearer_token
        self.internal_token = internal_token
        self.live_mode = live_mode
        self.default_headers = dict(default_headers or {})
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            follow_redirects=False,
        )

    @property
    def cookies(self) -> httpx.Cookies:
        return self._client.cookies

    def with_tokens(
        self,
        bearer_token: Optional[str] = None,
        internal_token: Optional[str] = None,
    ) -> "OpaqueHttpClient":
        return OpaqueHttpClient(
            base_url=self.base_url,
            timeout=self.timeout,
            bearer_token=bearer_token if bearer_token is not None else self.bearer_token,
            internal_token=internal_token if internal_token is not None else self.internal_token,
            live_mode=self.live_mode,
            default_headers=self.default_headers,
        )

    def _build_headers(self, headers: Optional[dict[str, str]]) -> dict[str, str]:
        merged = dict(self.default_headers)
        if self.bearer_token:
            merged.setdefault("Authorization", f"Bearer {self.bearer_token}")
        if self.internal_token:
            merged.setdefault("X-Internal-Token", self.internal_token)
        if headers:
            merged.update(headers)
        return merged

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Optional[dict[str, str]] = None,
        **kwargs: Any,
    ) -> httpx.Response:
        return self._client.request(
            method=method.upper(),
            url=url,
            headers=self._build_headers(headers),
            **kwargs,
        )

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs: Any) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)

    def probe_health(
        self,
        health_paths: tuple[str, ...] = ("/health", "/v1/health"),
    ) -> tuple[bool, str]:
        last_err = "no health paths checked"
        for path in health_paths:
            try:
                resp = self._client.get(path, timeout=min(self.timeout, 3.0))
                if 200 <= resp.status_code < 500:
                    return True, f"{path} -> {resp.status_code}"
                last_err = f"{path} -> HTTP {resp.status_code}"
            except httpx.HTTPError as exc:
                last_err = f"{path} -> {type(exc).__name__}: {exc}"
        return False, last_err

    def require_live_or_skip(
        self,
        service_name: str,
        health_paths: tuple[str, ...] = ("/health", "/v1/health"),
    ) -> None:
        """Enforce dual-mode gate: skip when offline, fail loudly if live mode unreachable."""
        if not self.live_mode:
            pytest.skip(
                f"[LIVE_SERVER_REQUIRED] {service_name} tests require FAFLOW_E2E_LIVE=1 "
                f"(target: {self.base_url})"
            )
        ok, detail = self.probe_health(health_paths=health_paths)
        if not ok:
            pytest.fail(
                f"[LIVE_SERVER_UNREACHABLE] {service_name} unreachable at {self.base_url}: {detail}"
            )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "OpaqueHttpClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


class DatabaseProbe:
    """Opaque-box PostgreSQL probe using psycopg2 (no ORM imports)."""

    def __init__(
        self,
        dsn: str,
        live_mode: bool = False,
        connect_timeout: int = 5,
    ) -> None:
        self.dsn = dsn
        self.live_mode = live_mode
        self.connect_timeout = connect_timeout

    def connect(self, dsn_override: Optional[str] = None, autocommit: bool = False):
        conn = psycopg2.connect(
            dsn_override or self.dsn,
            connect_timeout=self.connect_timeout,
        )
        conn.autocommit = autocommit
        return conn

    def is_reachable(self) -> tuple[bool, str]:
        try:
            conn = self.connect()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1;")
                    cur.fetchone()
                return True, "ok"
            finally:
                conn.close()
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"

    def require_db_or_skip(self) -> None:
        """Enforce dual-mode DB gate: skip offline, fail loudly if live DB unreachable."""
        if not self.live_mode:
            pytest.skip(
                f"[LIVE_DB_REQUIRED] PostgreSQL E2E tests require FAFLOW_E2E_LIVE=1 "
                f"(dsn: {self.dsn})"
            )
        ok, detail = self.is_reachable()
        if not ok:
            pytest.fail(
                f"[LIVE_DB_UNREACHABLE] PostgreSQL unreachable ({self.dsn}): {detail}"
            )

    @staticmethod
    def set_tenant_guc(
        cur: Any,
        tenant_uuid: Optional[str],
        active_role: Optional[str] = None,
        department_id: Optional[int] = None,
    ) -> None:
        cur.execute(
            "SELECT set_config('governence.tenant_id', %s, true);",
            ("" if tenant_uuid is None else str(tenant_uuid),),
        )
        if active_role is not None:
            cur.execute(
                "SELECT set_config('governence.active_role', %s, true);",
                (active_role,),
            )
        if department_id is not None:
            cur.execute(
                "SELECT set_config('governence.active_department_id', %s, true);",
                (str(department_id),),
            )
