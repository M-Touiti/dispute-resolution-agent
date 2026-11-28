"""Approval tokens as docs/approval-token.md defines them: JCS, compact JWS, Ed25519 keys in the JDK's encodings."""

import base64
import hashlib
import json
from dataclasses import dataclass

from gateprobe import ed25519

_PKCS8_PREFIX = bytes.fromhex("302e020100300506032b657004220420")
_X509_PREFIX = bytes.fromhex("302a300506032b6570032100")
_MAX_SAFE = 2**53 - 1


def canonical(value: object) -> str:
    """JCS (RFC 8785) for the subset docs/approval-token.md covers: no fractions, integers within 2^53."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        if abs(value) > _MAX_SAFE:
            raise ValueError("integer beyond 2^53")
        return str(value)
    if isinstance(value, str):
        if any(0xD800 <= ord(c) <= 0xDFFF for c in value):
            raise ValueError("lone surrogate")
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ",".join(canonical(v) for v in value) + "]"
    if isinstance(value, dict):
        # Member names in UTF-16 code-unit order, as Java's String.compareTo and JavaScript's sort.
        names = sorted(value, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(canonical(k) + ":" + canonical(value[k]) for k in names) + "}"
    raise ValueError(f"cannot canonicalise {type(value).__name__}")


def arguments_hash(arguments: dict) -> str:
    """The `args` claim: SHA-256 of the canonical arguments without `approval_token`."""
    args = {k: v for k, v in arguments.items() if k != "approval_token"}
    return hashlib.sha256(canonical(args).encode()).hexdigest()


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@dataclass(frozen=True)
class SigningKey:
    seed: bytes

    @classmethod
    def from_pkcs8(cls, text: str) -> "SigningKey":
        der = base64.b64decode(text.strip())
        if len(der) != 48 or not der.startswith(_PKCS8_PREFIX):
            raise ValueError("not an Ed25519 PKCS#8 private key")
        return cls(der[-32:])

    @property
    def public_key(self) -> bytes:
        return ed25519.public_key(self.seed)

    @property
    def kid(self) -> str:
        return kid_of(self.public_key)

    def x509(self) -> str:
        return base64.b64encode(_X509_PREFIX + self.public_key).decode()


def kid_of(public_key: bytes) -> str:
    return hashlib.sha256(public_key).hexdigest()[:16]


def kid_of_x509(text: str) -> str:
    der = base64.b64decode(text.strip())
    if len(der) != 44 or not der.startswith(_X509_PREFIX):
        raise ValueError("not an Ed25519 X.509 public key")
    return kid_of(der[-32:])


def sign_token(key: SigningKey, claims: dict, kid: str | None = None, header: dict | None = None) -> str:
    """A compact JWS over `claims`; `kid` and `header` override the header, to forge one for a probe."""
    head = header or {"alg": "EdDSA", "kid": kid or key.kid, "typ": "approval+jwt"}
    signing_input = b64url(canonical(head).encode()) + "." + b64url(canonical(claims).encode())
    return signing_input + "." + b64url(ed25519.sign(key.seed, signing_input.encode("ascii")))


def claims(jti: str, dispute_id: str, tool: str, arguments: dict, iat: int, ttl: int = 300) -> dict:
    return {
        "v": 1,
        "jti": jti,
        "sub": dispute_id,
        "act": tool,
        "args": arguments_hash(arguments),
        "rev": "gate-probe",
        "iat": iat,
        "exp": iat + ttl,
    }
