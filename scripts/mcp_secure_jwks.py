"""Select an explicitly pinned RSA public key from an offline JWKS snapshot."""

import base64
import hashlib
import hmac
import json
import re

from scripts.mcp_oauth_preflight import _invalid_constant, _unique_pairs
from scripts.mcp_secure_auth import TokenPolicy, _identifier


MAX_JWKS_BYTES = 65_536
MAX_KEYS = 32
_PRIVATE_FIELDS = frozenset({"d", "p", "q", "dp", "dq", "qi", "oth", "k"})
_BASE64URL = re.compile(r"[A-Za-z0-9_-]+")
_ERROR = "Invalid or unapproved public signing key snapshot."


def _encode(data):
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _decode(value, max_length):
    if (not isinstance(value, str) or not 1 <= len(value) <= max_length or
            not _BASE64URL.fullmatch(value)):
        raise ValueError(_ERROR)
    data = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if _encode(data) != value:
        raise ValueError(_ERROR)
    return data


def _integer(value, max_length):
    data = _decode(value, max_length)
    if not data or data[0] == 0:
        raise ValueError(_ERROR)
    return int.from_bytes(data, "big")


def select_public_key(data, *, key_id, thumbprint):
    """Return only the RSA key matching an independently approved RFC 7638 pin."""
    from cryptography.hazmat.primitives.asymmetric import rsa

    try:
        if (not isinstance(data, bytes) or not 1 <= len(data) <= MAX_JWKS_BYTES or
                not _identifier(key_id) or len(_decode(thumbprint, 43)) != 32):
            raise ValueError(_ERROR)
        document = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs,
                              parse_constant=_invalid_constant)
        if not isinstance(document, dict) or set(document) != {"keys"}:
            raise ValueError(_ERROR)
        keys = document["keys"]
        if not isinstance(keys, list) or not 1 <= len(keys) <= MAX_KEYS:
            raise ValueError(_ERROR)
        by_id = {}
        for key in keys:
            if (not isinstance(key, dict) or not _identifier(key.get("kid")) or
                    key["kid"] in by_id or _PRIVATE_FIELDS.intersection(key)):
                raise ValueError(_ERROR)
            by_id[key["kid"]] = key
        selected = by_id[key_id]
        if (selected.get("kty") != "RSA" or selected.get("alg", "RS256") != "RS256" or
                selected.get("use", "sig") != "sig" or
                selected.get("key_ops", ["verify"]) != ["verify"] or
                "x5u" in selected or "jku" in selected):
            raise ValueError(_ERROR)
        n = _integer(selected.get("n"), 683)
        e = _integer(selected.get("e"), 6)
        if not 2048 <= n.bit_length() <= 4096 or n % 2 == 0 or e != 65537:
            raise ValueError(_ERROR)
        canonical = json.dumps({name: selected[name] for name in ("e", "kty", "n")},
                               sort_keys=True, separators=(",", ":")).encode("ascii")
        actual = _encode(hashlib.sha256(canonical).digest())
        if not hmac.compare_digest(actual, thumbprint):
            raise ValueError(_ERROR)
        return rsa.RSAPublicNumbers(e, n).public_key()
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise ValueError(_ERROR) from None


def policy_from_jwks(data, *, issuer, resource, key_id, thumbprint,
                     allowed_subjects, allowed_clients):
    """Construct the existing strict single-key policy; no automatic rotation."""
    key = select_public_key(data, key_id=key_id, thumbprint=thumbprint)
    return TokenPolicy(issuer, resource, key_id, key, allowed_subjects, allowed_clients)
