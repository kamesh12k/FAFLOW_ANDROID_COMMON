from __future__ import annotations

import base64
import enum
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt
import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import JWTError, jwt

from app.config import NON_DEV_ENVIRONMENTS, settings

logger = logging.getLogger(__name__)

# Using bcrypt directly rather than passlib's CryptContext wrapper.
# passlib 1.7.4 (the latest release) reads an internal `bcrypt.__about__`
# attribute that newer bcrypt releases (4.1+) removed, producing a noisy
# "(trapped) error reading bcrypt version" AttributeError on every hash/
# verify call. It's non-fatal but confusing, and passlib has not shipped a
# fix. Calling bcrypt's stable hashpw/checkpw API directly avoids it
# entirely while keeping the same hash format ($2b$ — interchangeable with
# any existing passlib-bcrypt hashes, including the ones in seed.sql).

BCRYPT_ROUNDS = 12
BCRYPT_MAX_BYTES = 72  # hard limit of the bcrypt/Blowfish algorithm itself

DEFAULT_BOOTSTRAP_PASSWORD = "admin"
MIN_PASSWORD_LENGTH = 8

MAX_ACCESS_TOKEN_MINUTES = 15
ALLOWED_JWT_ALGORITHMS = ("RS256",)

# Canonical permission matrix aligned with GOVERNANCE OS governence.erp.roles
ROLE_PERMISSIONS: dict[str, list[str]] = {
    "FACULTY": ["attendance:write", "exam:view_schedule", "leave:apply", "marks:enter"],
    "TEACHER": ["attendance:write", "exam:view_schedule", "leave:apply", "marks:enter"],
    "HOD": ["attendance:write", "attendance:approve_od", "exam:view_schedule", "leave:approve_tier1", "timetable:manage"],
    "DEAN": ["academics:manage", "exam:view_schedule", "leave:approve_tier2", "approvals:propose", "approvals:approve"],
    "CONTROLLER_OF_EXAMS": ["exam:manage", "exam:allocate_seating", "exam:publish_results", "exam:moderate_grades", "approvals:propose", "approvals:approve"],
    "EXAM_SUPERINTENDENT": ["exam:manage", "exam:allocate_seating", "exam:invigilators", "exam:hall_tickets", "approvals:propose"],
    "PRINCIPAL": ["institution:manage", "exam:publish_results", "leave:approve_tier3", "policy:manage", "approvals:propose", "approvals:approve"],
    "FINANCE_OFFICER": ["finance:manage", "fees:collect", "ledger:post", "approvals:propose", "approvals:approve"],
    "STUDENT": ["student:view_profile", "attendance:view_own", "exam:download_hall_ticket", "fees:pay"],
    "PARENT": ["parent:view_ward", "attendance:view_ward", "fees:pay"],
    "MANAGER": ["staff:manage", "leave:approve_tier1"],
    "LAB_STAFF": ["staff:view_profile", "leave:apply"],
    "NON_TEACHING_STAFF": ["staff:view_profile", "leave:apply"],
    "GOVERNANCE": ["governance:view", "policy:manage", "approvals:approve"],
    "PLATFORMADMIN": ["*"],
    "PLATFORM_ADMIN": ["*"],
    "SYSTEM_ADMIN": ["*"],
    "ADMIN": ["*"],
}


def is_non_dev_env() -> bool:
    return any(
        (val or "").strip().lower() in NON_DEV_ENVIRONMENTS
        for val in (os.getenv("GOVERNENCE_ENV"), os.getenv("ENVIRONMENT"), settings.ENVIRONMENT)
    )


def _validate_password_length(password: str) -> None:
    """bcrypt silently truncated passwords over 72 bytes in older releases;
    bcrypt 5.0+ raises ValueError instead. Either way, checking explicitly
    here gives a clear 400 error message instead of a confusing exception
    (or, in pre-5.0 bcrypt, a security footgun where only the first 72
    bytes actually matter). Measured in UTF-8 bytes, not characters, since
    multi-byte characters make those two counts diverge."""
    if len(password.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError(f"Password must be at most {BCRYPT_MAX_BYTES} bytes long")


def validate_password_strength(password: str, *, forbid_default: bool = False) -> None:
    """Used wherever a human picks a *new* password (registration, admin
    creation, first-login setup) — not on every login verify, where we just
    want to compare hashes regardless of how weak a legacy password is.
    Raises ValueError with a user-facing message on failure."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long")
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise ValueError("Password must contain at least one letter and one number")
    if forbid_default and password.lower() == DEFAULT_BOOTSTRAP_PASSWORD:
        raise ValueError(f'Password cannot be the default value ("{DEFAULT_BOOTSTRAP_PASSWORD}")')


def hash_password(password: str) -> str:
    _validate_password_length(password)
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        _validate_password_length(plain)
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        # Malformed/foreign hash format, or an over-length password —
        # treat as a failed verification rather than letting an exception
        # bubble up as an unhandled 500.
        return False


# ---------------------------------------------------------------------------
# RSA Key Management (RS256) & JWKS Cache
# ---------------------------------------------------------------------------

_rsa_lock = threading.Lock()
_ephemeral_private_pem: Optional[str] = None
_ephemeral_public_pem: Optional[str] = None


def _normalize_pem(raw: str) -> str:
    return raw.strip().replace("\\n", "\n") if raw else ""


def _generate_ephemeral_rsa_pair() -> tuple[str, str]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return priv_pem, pub_pem


def _get_local_rsa_private_pem() -> str:
    global _ephemeral_private_pem, _ephemeral_public_pem
    configured = _normalize_pem(os.getenv("OIDC_PRIVATE_KEY_PEM") or settings.OIDC_PRIVATE_KEY_PEM)
    if configured:
        return configured

    if is_non_dev_env():
        raise RuntimeError(
            "OIDC_PRIVATE_KEY_PEM must be configured in staging/production environments for RS256 token signing"
        )

    with _rsa_lock:
        if _ephemeral_private_pem is None:
            _ephemeral_private_pem, _ephemeral_public_pem = _generate_ephemeral_rsa_pair()
            logger.info("Initialized ephemeral process-local RS256 keypair for non-production environment")
        return _ephemeral_private_pem


def _get_local_rsa_public_pem() -> Optional[str]:
    global _ephemeral_private_pem, _ephemeral_public_pem
    configured_pub = _normalize_pem(os.getenv("OIDC_PUBLIC_KEY_PEM") or settings.OIDC_PUBLIC_KEY_PEM)
    if configured_pub:
        return configured_pub

    configured_priv = _normalize_pem(os.getenv("OIDC_PRIVATE_KEY_PEM") or settings.OIDC_PRIVATE_KEY_PEM)
    if configured_priv:
        priv_obj = serialization.load_pem_private_key(configured_priv.encode("ascii"), password=None)
        return priv_obj.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")

    if is_non_dev_env():
        return None

    with _rsa_lock:
        if _ephemeral_public_pem is None:
            _ephemeral_private_pem, _ephemeral_public_pem = _generate_ephemeral_rsa_pair()
        return _ephemeral_public_pem


def _b64url_uint(val: int) -> str:
    byte_len = max(1, (val.bit_length() + 7) // 8)
    raw = val.to_bytes(byte_len, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode_int(raw: str) -> int:
    padded = raw + "=" * (-len(raw) % 4)
    return int.from_bytes(base64.urlsafe_b64decode(padded.encode("ascii")), "big")


def jwk_to_pem(jwk: dict[str, Any]) -> str:
    if jwk.get("kty") != "RSA":
        raise ValueError(f"Unsupported JWK kty: {jwk.get('kty')}")
    n = _b64url_decode_int(jwk["n"])
    e = _b64url_decode_int(jwk["e"])
    pub_key = rsa.RSAPublicNumbers(e=e, n=n).public_key()
    return pub_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


def get_local_jwks() -> dict[str, list[dict[str, str]]]:
    pub_pem = _get_local_rsa_public_pem()
    if not pub_pem:
        return {"keys": []}
    pub_obj = serialization.load_pem_public_key(pub_pem.encode("ascii"))
    numbers = pub_obj.public_numbers()
    kid = os.getenv("OIDC_KEY_ID") or settings.OIDC_KEY_ID
    return {
        "keys": [
            {
                "kty": "RSA",
                "kid": kid,
                "use": "sig",
                "alg": "RS256",
                "n": _b64url_uint(numbers.n),
                "e": _b64url_uint(numbers.e),
            }
        ]
    }


class JWKSCache:
    """Thread-safe RS256 JWKS fetcher with TTL caching and unknown-kid refresh."""

    def __init__(
        self,
        jwks_url: Optional[str] = None,
        ttl_seconds: Optional[int] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self._jwks_url = jwks_url
        self._ttl_seconds = ttl_seconds
        self._http_client = http_client
        self._lock = threading.Lock()
        self._keys: dict[str, str] = {}
        self._fetched_at: float = 0.0

    @property
    def jwks_url(self) -> str:
        if self._jwks_url is not None:
            return self._jwks_url
        return (os.getenv("OIDC_JWKS_URL") or settings.OIDC_JWKS_URL or "").strip()

    @property
    def ttl_seconds(self) -> int:
        if self._ttl_seconds is not None:
            return int(self._ttl_seconds)
        return int(os.getenv("OIDC_JWKS_TTL_SECONDS") or settings.OIDC_JWKS_TTL_SECONDS or 3600)

    def invalidate(self) -> None:
        with self._lock:
            self._keys.clear()
            self._fetched_at = 0.0

    def seed_key(self, kid: str, public_pem: str) -> None:
        with self._lock:
            self._keys[kid] = public_pem
            if self._fetched_at == 0.0:
                self._fetched_at = time.monotonic()

    def _is_fresh(self) -> bool:
        return bool(self._keys) and (time.monotonic() - self._fetched_at) < self.ttl_seconds

    def refresh(self) -> dict[str, str]:
        url = self.jwks_url
        if not url:
            return {}
        if self._http_client is not None:
            resp = self._http_client.get(url, timeout=5.0)
            resp.raise_for_status()
            payload = resp.json()
        else:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(url)
                resp.raise_for_status()
                payload = resp.json()

        parsed: dict[str, str] = {}
        for key_dict in payload.get("keys", []):
            kid = key_dict.get("kid")
            if not kid or key_dict.get("kty") != "RSA":
                continue
            try:
                parsed[str(kid)] = jwk_to_pem(key_dict)
            except Exception as exc:
                logger.warning("Skipping invalid JWK kid=%s: %s", kid, exc)

        with self._lock:
            self._keys = parsed
            self._fetched_at = time.monotonic()
        return dict(parsed)

    def get_key(self, kid: Optional[str], *, force_refresh: bool = False) -> Optional[str]:
        if not kid:
            return None

        if not force_refresh:
            with self._lock:
                if self._is_fresh() and kid in self._keys:
                    return self._keys[kid]

        # Either TTL expired, force_refresh requested, or unknown kid (key rotation)
        try:
            self.refresh()
        except Exception as exc:
            logger.warning("JWKS fetch failed from %s: %s", self.jwks_url, exc)
            return None

        with self._lock:
            return self._keys.get(kid)


jwks_cache = JWKSCache()


# ---------------------------------------------------------------------------
# Role, Permission & Claim Normalization
# ---------------------------------------------------------------------------

def normalize_role(role: Any) -> str:
    if role is None:
        return ""
    if isinstance(role, enum.Enum):
        role = role.value
    return str(role).strip().upper()


def effective_user_role(user: Any, active_role: Optional[str] = None) -> str:
    """Return normalized UPPERCASE role: explicit active_role -> HTTP _request_rls_state -> user.role."""
    if isinstance(active_role, str) and active_role.strip():
        return normalize_role(active_role)
    from app.database import get_current_active_role
    ctx_role = get_current_active_role()
    if ctx_role:
        return ctx_role
    return normalize_role(getattr(user, "role", None))


def effective_department_id(user: Any, department_id: Optional[int] = None) -> Optional[int]:
    """Return effective int department_id: explicit arg -> HTTP _request_rls_state -> user.department_id."""
    if isinstance(department_id, int) and not isinstance(department_id, bool):
        return department_id
    from app.database import get_current_active_department_id
    ctx_dept = get_current_active_department_id()
    if ctx_dept is not None:
        return ctx_dept
    raw = getattr(user, "department_id", None)
    return raw if isinstance(raw, int) and not isinstance(raw, bool) else None


def get_permissions_for_role(role: Any) -> list[str]:
    return list(ROLE_PERMISSIONS.get(normalize_role(role), []))


def get_user_assigned_roles(user: Any) -> list[str]:
    raw_role = getattr(user, "role", None)
    base_role = normalize_role(raw_role)
    roles: list[str] = []
    if base_role:
        roles.append(base_role)

    admin_level = getattr(user, "admin_level", None)
    admin_level_val = admin_level.value if isinstance(admin_level, enum.Enum) else str(admin_level or "").lower()

    if base_role == "ADMIN" and admin_level_val == "secondary_admin":
        roles.extend(["HOD", "TEACHER"])
    elif base_role == "ADMIN" and admin_level_val == "super_admin":
        roles.extend(["HOD", "TEACHER"])
    elif base_role == "SYSTEM_ADMIN":
        roles.extend(["ADMIN", "PLATFORMADMIN"])
    elif base_role == "DEAN":
        roles.extend(["HOD", "TEACHER"])
    elif base_role == "HOD":
        roles.append("TEACHER")
    elif base_role == "CONTROLLER_OF_EXAMS":
        roles.extend(["EXAM_SUPERINTENDENT", "TEACHER"])
    elif base_role == "PRINCIPAL":
        roles.append("DEAN")

    extra = getattr(user, "assigned_roles", None)
    if isinstance(extra, (list, tuple, set)):
        for r in extra:
            norm = normalize_role(r)
            if norm:
                roles.append(norm)

    seen: set[str] = set()
    deduped: list[str] = []
    for r in roles:
        if r not in seen:
            seen.add(r)
            deduped.append(r)
    return deduped


def build_user_claims(
    user: Any,
    *,
    active_role: Optional[str] = None,
    roles: Optional[list[str]] = None,
    permissions: Optional[list[str]] = None,
    tenant_id: Optional[str] = None,
    department_id: Optional[int | str] = None,
) -> dict[str, Any]:
    from app.database import DEFAULT_TENANT_STR

    raw_tid = tenant_id if tenant_id is not None else getattr(user, "tenant_id", None)
    if isinstance(raw_tid, uuid.UUID):
        tid_str = str(raw_tid)
    elif isinstance(raw_tid, str) and raw_tid.strip():
        tid_str = raw_tid.strip()
    else:
        tid_str = DEFAULT_TENANT_STR

    raw_email = getattr(user, "email", None)
    email_str = raw_email if isinstance(raw_email, str) else ""

    raw_name = getattr(user, "name", None)
    name_str = raw_name if isinstance(raw_name, str) else ""

    raw_dept = department_id if department_id is not None else getattr(user, "department_id", None)
    dept_val: Optional[int | str] = raw_dept if isinstance(raw_dept, (int, str)) and not isinstance(raw_dept, bool) else None

    raw_role = getattr(user, "role", None)
    role_lower = raw_role.value if isinstance(raw_role, enum.Enum) else (str(raw_role) if isinstance(raw_role, str) else "teacher")

    assigned = [normalize_role(r) for r in roles if normalize_role(r)] if roles else get_user_assigned_roles(user)
    if not assigned:
        assigned = [normalize_role(role_lower)]

    eff_active = normalize_role(active_role) if active_role else normalize_role(role_lower)
    if eff_active and eff_active not in assigned:
        assigned.insert(0, eff_active)

    eff_perms = list(permissions) if permissions is not None else get_permissions_for_role(eff_active)

    raw_id = getattr(user, "id", None)
    sub_str = str(raw_id) if isinstance(raw_id, (int, str, uuid.UUID)) else "0"

    return {
        "sub": sub_str,
        "tenant_id": tid_str,
        "email": email_str,
        "name": name_str,
        "department_id": dept_val,
        "role": role_lower,
        "roles": assigned,
        "active_role": eff_active,
        "permissions": eff_perms,
    }


def _sanitize_claims(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(v, enum.Enum):
            out[k] = v.value
        elif isinstance(v, uuid.UUID):
            out[k] = str(v)
        else:
            out[k] = v
    return out


# ---------------------------------------------------------------------------
# RS256 Access & Refresh Token Lifecycle
# ---------------------------------------------------------------------------

def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    payload = _sanitize_claims(data)
    now = datetime.now(timezone.utc)

    requested_delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    max_delta = timedelta(minutes=MAX_ACCESS_TOKEN_MINUTES)
    effective_delta = min(requested_delta, max_delta)
    expire = now + effective_delta

    if "active_role" in payload or "role" in payload:
        payload["active_role"] = normalize_role(payload.get("active_role") or payload.get("role"))
    if isinstance(payload.get("roles"), (list, tuple, set)):
        payload["roles"] = [normalize_role(r) for r in payload["roles"] if normalize_role(r)]

    payload.setdefault("iss", os.getenv("OIDC_ISSUER") or settings.OIDC_ISSUER)
    payload.setdefault("aud", os.getenv("OIDC_AUDIENCE") or settings.OIDC_AUDIENCE)
    payload["typ"] = "access"
    payload["iat"] = int(now.timestamp())
    payload["exp"] = expire

    private_pem = _get_local_rsa_private_pem()
    kid = os.getenv("OIDC_KEY_ID") or settings.OIDC_KEY_ID
    return jwt.encode(
        payload,
        private_pem,
        algorithm="RS256",
        headers={"kid": kid},
    )


def create_refresh_token(data: dict, expires_delta: timedelta | None = None) -> str:
    payload = _sanitize_claims(data)
    now = datetime.now(timezone.utc)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES)
    )
    expire = now + delta

    if "active_role" in payload or "role" in payload:
        payload["active_role"] = normalize_role(payload.get("active_role") or payload.get("role"))
    if isinstance(payload.get("roles"), (list, tuple, set)):
        payload["roles"] = [normalize_role(r) for r in payload["roles"] if normalize_role(r)]

    payload.setdefault("iss", os.getenv("OIDC_ISSUER") or settings.OIDC_ISSUER)
    payload.setdefault("aud", os.getenv("OIDC_AUDIENCE") or settings.OIDC_AUDIENCE)
    payload["typ"] = "refresh"
    payload.setdefault("jti", str(uuid.uuid4()))
    payload["iat"] = int(now.timestamp())
    payload["exp"] = expire

    private_pem = _get_local_rsa_private_pem()
    kid = os.getenv("OIDC_KEY_ID") or settings.OIDC_KEY_ID
    return jwt.encode(
        payload,
        private_pem,
        algorithm="RS256",
        headers={"kid": kid},
    )


def _resolve_verification_key(token: str) -> Optional[str]:
    try:
        header = jwt.get_unverified_header(token)
    except JWTError:
        return None

    alg = str(header.get("alg") or "").upper()
    if alg != "RS256":
        return None

    kid = header.get("kid")
    jwks_url = jwks_cache.jwks_url
    if jwks_url:
        # When JWKS URL is configured, look up by kid (with auto-refresh on unknown kid)
        key = jwks_cache.get_key(str(kid) if kid else None)
        if key:
            return key
        # If local key matches kid in dev mode only, fall back
        if not is_non_dev_env():
            local_kid = os.getenv("OIDC_KEY_ID") or settings.OIDC_KEY_ID
            if kid and str(kid) == local_kid:
                return _get_local_rsa_public_pem()
        return None

    return _get_local_rsa_public_pem()


def decode_token(token: str, *, expected_typ: str | None = "access") -> dict:
    if not token or not isinstance(token, str):
        return {}

    try:
        header = jwt.get_unverified_header(token)
    except JWTError:
        return {}

    # Strictly enforce RS256 and reject alg=none, HS256, etc.
    if str(header.get("alg") or "").upper() != "RS256":
        return {}

    verify_key = _resolve_verification_key(token)
    if not verify_key:
        return {}

    issuer = (os.getenv("OIDC_ISSUER") or settings.OIDC_ISSUER or "").strip()
    audience = (os.getenv("OIDC_AUDIENCE") or settings.OIDC_AUDIENCE or "").strip()

    options = {
        "verify_signature": True,
        "verify_exp": True,
        "verify_iss": bool(issuer),
        "verify_aud": bool(audience),
    }

    try:
        payload = jwt.decode(
            token,
            verify_key,
            algorithms=["RS256"],
            issuer=issuer or None,
            audience=audience or None,
            options=options,
        )
    except JWTError:
        return {}

    tok_typ = payload.get("typ")
    exp = payload.get("exp")
    if exp is None:
        return {}
    if expected_typ == "refresh":
        if tok_typ != "refresh":
            return {}
    elif expected_typ == "access":
        if tok_typ == "refresh":
            return {}
        # Enforce <= 15 minute access token TTL cap (with 60s clock skew allowance)
        iat = payload.get("iat")
        now_ts = datetime.now(timezone.utc).timestamp()
        if (float(exp) - now_ts) > (MAX_ACCESS_TOKEN_MINUTES * 60 + 60):
            return {}
        if iat is not None and (float(exp) - float(iat)) > (MAX_ACCESS_TOKEN_MINUTES * 60 + 60):
            return {}

    if "active_role" in payload:
        payload["active_role"] = normalize_role(payload["active_role"])
    elif "role" in payload:
        payload["active_role"] = normalize_role(payload["role"])

    if isinstance(payload.get("roles"), list):
        payload["roles"] = [normalize_role(r) for r in payload["roles"] if normalize_role(r)]

    return payload


def decode_refresh_token(token: str) -> dict:
    return decode_token(token, expected_typ="refresh")
