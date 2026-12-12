"""Cryptographic, WCAG 2.2 contrast, and canonical digest helpers for opaque-box E2E tests."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from jose import jwt as jose_jwt


def _b64url_uint(val: int) -> str:
    byte_len = max(1, (val.bit_length() + 7) // 8)
    raw = val.to_bytes(byte_len, byteorder="big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


class RS256TestIssuer:
    """Ephemeral RS256 OIDC test issuer using cryptography + python-jose (never pyjwt)."""

    def __init__(
        self,
        kid: str = "e2e-test-rsa-key-1",
        issuer: str = "https://auth.governence.internal",
        audience: str = "governence-platform",
        key_size: int = 2048,
    ) -> None:
        self.kid = kid
        self.issuer = issuer
        self.audience = audience
        self._private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=key_size,
        )
        self._public_key = self._private_key.public_key()
        self.private_pem = self._private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("ascii")
        self.public_pem = self._public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")

    def jwk(self) -> dict[str, str]:
        nums = self._public_key.public_numbers()
        return {
            "kty": "RSA",
            "use": "sig",
            "alg": "RS256",
            "kid": self.kid,
            "n": _b64url_uint(nums.n),
            "e": _b64url_uint(nums.e),
        }

    def jwks(self) -> dict[str, list[dict[str, str]]]:
        return {"keys": [self.jwk()]}

    def issue_token(
        self,
        claims: dict[str, Any],
        ttl_seconds: int = 900,
        headers: Optional[dict[str, str]] = None,
    ) -> str:
        now = int(time.time())
        payload = {
            "iss": self.issuer,
            "aud": self.audience,
            "iat": now,
            "exp": now + ttl_seconds,
            **claims,
        }
        hdrs = {"kid": self.kid, "alg": "RS256", "typ": "JWT"}
        if headers:
            hdrs.update(headers)
        return jose_jwt.encode(payload, self.private_pem, algorithm="RS256", headers=hdrs)

    def verify_token(
        self,
        token: str,
        *,
        use_jwks: bool = False,
        audience: Optional[str] = None,
        issuer: Optional[str] = None,
    ) -> dict[str, Any]:
        key: Any = self.jwks() if use_jwks else self.public_pem
        return jose_jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=audience or self.audience,
            issuer=issuer or self.issuer,
        )

    def forge_hs256_with_public_pem(self, claims: dict[str, Any]) -> str:
        """Create an alg-confusion HS256 token signed with the public PEM (must be rejected)."""
        now = int(time.time())
        payload = {
            "iss": self.issuer,
            "aud": self.audience,
            "iat": now,
            "exp": now + 900,
            **claims,
        }
        hdr_b64 = base64.urlsafe_b64encode(
            json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8")
        ).rstrip(b"=")
        pay_b64 = base64.urlsafe_b64encode(
            json.dumps(payload, separators=(",", ":")).encode("utf-8")
        ).rstrip(b"=")
        signing_input = hdr_b64 + b"." + pay_b64
        sig = hmac.new(
            self.public_pem.encode("utf-8"),
            signing_input,
            hashlib.sha256,
        ).digest()
        sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=")
        return (signing_input + b"." + sig_b64).decode("ascii")


class Ed25519Helper:
    """Ed25519 signing/verification helper for instruction envelopes and hall ticket QR payloads."""

    def __init__(self, private_key: Optional[ed25519.Ed25519PrivateKey] = None) -> None:
        self._private_key = private_key or ed25519.Ed25519PrivateKey.generate()
        self._public_key = self._private_key.public_key()

    @classmethod
    def generate(cls) -> "Ed25519Helper":
        return cls()

    @property
    def public_key_bytes(self) -> bytes:
        return self._public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )

    @property
    def public_key_hex(self) -> str:
        return self.public_key_bytes.hex()

    def sign_bytes(self, message: bytes) -> bytes:
        return self._private_key.sign(message)

    def sign_hex(self, message: bytes) -> str:
        return self.sign_bytes(message).hex()

    @staticmethod
    def verify_bytes(message: bytes, signature: bytes, public_key_bytes: bytes) -> bool:
        try:
            pub = ed25519.Ed25519PublicKey.from_public_bytes(public_key_bytes)
            pub.verify(signature, message)
            return True
        except (InvalidSignature, ValueError):
            return False

    def verify(self, message: bytes, signature: bytes) -> bool:
        return self.verify_bytes(message, signature, self.public_key_bytes)

    @staticmethod
    def compute_parameter_hash(parameters: Optional[dict[str, Any]]) -> str:
        canon = json.dumps(parameters or {}, separators=(",", ":"), sort_keys=True).encode("utf-8")
        return hashlib.sha256(canon).hexdigest()

    @staticmethod
    def canonical_instruction_payload(
        plan_id: str,
        node_id: str,
        capability: str,
        parameter_hash: str,
        expires_at_unix: int,
        nonce: str,
    ) -> bytes:
        return (
            f"{plan_id}|{node_id}|{capability}|{parameter_hash}|{int(expires_at_unix)}|{nonce}"
        ).encode("utf-8")

    def sign_instruction_envelope(
        self,
        *,
        node_id: str,
        capability: str,
        parameters: Optional[dict[str, Any]] = None,
        expires_at_unix: Optional[int] = None,
        nonce: Optional[str] = None,
        plan_id: Optional[str] = None,
        approvers: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        pid = plan_id or str(uuid.uuid4())
        exp_unix = int(expires_at_unix if expires_at_unix is not None else time.time() + 300)
        nc = nonce or uuid.uuid4().hex
        params = dict(parameters or {})
        phash = self.compute_parameter_hash(params)
        payload = self.canonical_instruction_payload(pid, node_id, capability, phash, exp_unix, nc)
        sig_hex = self.sign_hex(payload)
        return {
            "instruction": {
                "plan_id": pid,
                "node_id": node_id,
                "capability": capability,
                "parameters": params,
                "parameter_hash": phash,
                "expires_at": datetime.fromtimestamp(exp_unix, tz=timezone.utc)
                .isoformat()
                .replace("+00:00", "Z"),
                "expires_at_unix": exp_unix,
                "nonce": nc,
                "approvers": list(approvers or []),
            },
            "signature": sig_hex,
        }

    @classmethod
    def verify_instruction_envelope(
        cls,
        envelope: dict[str, Any],
        public_key_bytes: bytes,
    ) -> bool:
        try:
            inst = envelope["instruction"]
            sig = bytes.fromhex(envelope["signature"])
            expected_phash = cls.compute_parameter_hash(inst.get("parameters"))
            if expected_phash != inst.get("parameter_hash"):
                return False
            exp_unix = inst.get("expires_at_unix")
            if exp_unix is None:
                dt = datetime.fromisoformat(str(inst["expires_at"]).replace("Z", "+00:00"))
                exp_unix = int(dt.timestamp())
            payload = cls.canonical_instruction_payload(
                str(inst["plan_id"]),
                str(inst["node_id"]),
                str(inst["capability"]),
                expected_phash,
                int(exp_unix),
                str(inst["nonce"]),
            )
            return cls.verify_bytes(payload, sig, public_key_bytes)
        except (KeyError, TypeError, ValueError):
            return False


def _marshal_go_canonical_json(obj: Any) -> bytes:
    """Serialize JSON matching Go encoding/json.Marshal (sorted keys, compact, HTML-escaped)."""
    s = json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
    s = (
        s.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    return s.encode("utf-8")


def _digest_payload(payload: Any) -> str:
    if payload is None or payload == b"" or payload == "":
        return ""
    if isinstance(payload, (bytes, bytearray)):
        if len(payload) == 0:
            return ""
        try:
            parsed = json.loads(payload.decode("utf-8"))
            return hashlib.sha256(_marshal_go_canonical_json(parsed)).hexdigest()
        except Exception:
            return hashlib.sha256(bytes(payload)).hexdigest()
    if isinstance(payload, str):
        try:
            parsed = json.loads(payload)
            return hashlib.sha256(_marshal_go_canonical_json(parsed)).hexdigest()
        except Exception:
            return hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return hashlib.sha256(_marshal_go_canonical_json(payload)).hexdigest()


def _format_occurred_at(val: Any) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, datetime):
        utc = val.astimezone(timezone.utc)
        if utc.microsecond:
            frac = f"{utc.microsecond:06d}".rstrip("0")
            return utc.strftime("%Y-%m-%dT%H:%M:%S") + f".{frac}Z"
        return utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(val)


def canonical_audit_event_string(event: dict[str, Any]) -> str:
    """Build canonical 14-field length-prefixed pipe-delimited preimage matching GOVERNANCE OS audit.go."""
    zero_uuid = "00000000-0000-0000-0000-000000000000"
    fields = [
        str(event.get("id") or zero_uuid),
        str(event.get("tenant_id") or zero_uuid),
        _format_occurred_at(event.get("occurred_at")),
        str(event.get("actor_id") or ""),
        str(event.get("actor_type") or ""),
        str(event.get("actor_ip") or ""),
        str(event.get("action") or ""),
        str(event.get("resource_type") or ""),
        str(event.get("resource_id") or zero_uuid),
        str(event.get("resource_namespace") or ""),
        str(event.get("decision") or ""),
        str(event.get("trace_id") or ""),
        _digest_payload(event.get("payload_before")),
        _digest_payload(event.get("payload_after")),
    ]
    return "|".join(f"{len(f.encode('utf-8'))}:{f}" for f in fields)


def compute_audit_hmac(event: dict[str, Any], prev_hash: str, key_bytes: bytes) -> str:
    """Compute keyed HMAC-SHA256 over full canonical event preimage + prev_hash."""
    if not key_bytes:
        raise ValueError("audit HMAC key must not be empty")
    canonical = canonical_audit_event_string(event)
    msg = f"{canonical}|{prev_hash}".encode("utf-8")
    return hmac.new(key_bytes, msg, hashlib.sha256).hexdigest()


def _parse_hex_rgb(hex_color: str) -> tuple[float, float, float]:
    s = hex_color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        raise ValueError(f"Expected #RRGGBB or #RGB hex color, got {hex_color!r}")
    r = int(s[0:2], 16) / 255.0
    g = int(s[2:4], 16) / 255.0
    b = int(s[4:6], 16) / 255.0
    return r, g, b


def _srgb_to_linear(channel: float) -> float:
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    r, g, b = _parse_hex_rgb(hex_color)
    return (
        0.2126 * _srgb_to_linear(r)
        + 0.7152 * _srgb_to_linear(g)
        + 0.0722 * _srgb_to_linear(b)
    )


def wcag_contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Compute WCAG 2.2 contrast ratio between foreground and background hex colors."""
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)
