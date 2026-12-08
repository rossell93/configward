"""Offline JWT access-token verification preview; no server or token issuance."""

from dataclasses import dataclass
import re
from urllib.parse import urlsplit


MAX_TOKEN_CHARS = 8192
MAX_LIFETIME_SECONDS = 900
REQUIRED_SCOPE = "configward:review"
_REQUIRED = ("iss", "aud", "sub", "client_id", "scope", "iat", "exp", "jti")
_COMPACT_JWT = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_SCOPE = re.compile(r"[\x21\x23-\x5b\x5d-\x7e]+")


def _identifier(value):
    return isinstance(value, str) and 0 < len(value) <= 256 and all("!" <= c <= "~" for c in value)


def _https_url(value, *, resource=False):
    if (not isinstance(value, str) or not 0 < len(value) <= 1024 or
            any(not "!" <= c <= "~" for c in value) or any(c in value for c in "\\?#")):
        return False
    try:
        parsed = urlsplit(value)
        _ = parsed.port
        return (value.startswith("https://") and bool(parsed.hostname) and
                parsed.username is None and parsed.password is None and
                (not resource or parsed.path == "/mcp"))
    except ValueError:
        return False


@dataclass(frozen=True, repr=False)
class Principal:
    subject: str
    client_id: str
    expires_at: int


@dataclass(frozen=True, repr=False)
class TokenPolicy:
    """One pinned issuer, resource and RSA public key; explicit caller allowlists."""

    issuer: str
    resource: str
    key_id: str
    public_key: object
    allowed_subjects: frozenset[str]
    allowed_clients: frozenset[str]

    def __post_init__(self):
        from cryptography.hazmat.primitives.asymmetric import rsa

        if (not _https_url(self.issuer) or not _https_url(self.resource, resource=True) or
                not _identifier(self.key_id) or not isinstance(self.public_key, rsa.RSAPublicKey) or
                self.public_key.key_size < 2048):
            raise ValueError("Invalid secure review token policy.")
        for allowlist in (self.allowed_subjects, self.allowed_clients):
            if (not isinstance(allowlist, frozenset) or not 1 <= len(allowlist) <= 100 or
                    not all(_identifier(value) for value in allowlist)):
                raise ValueError("Explicit secure review caller allowlists are required.")

    def verify(self, token):
        """Return a minimal verified principal or None. Never fetch keys or log tokens."""
        import jwt

        if (not isinstance(token, str) or len(token) > MAX_TOKEN_CHARS or
                not _COMPACT_JWT.fullmatch(token)):
            return None
        try:
            header = jwt.get_unverified_header(token)
            if (set(header) != {"alg", "typ", "kid"} or header["alg"] != "RS256" or
                    header["typ"] not in ("at+jwt", "application/at+jwt") or
                    header["kid"] != self.key_id):
                return None
            claims = jwt.decode(token, self.public_key, algorithms=["RS256"],
                                issuer=self.issuer, audience=self.resource,
                                options={"require": list(_REQUIRED), "strict_aud": True},
                                leeway=0)
            if (claims["iss"] != self.issuer or claims["aud"] != self.resource or
                    not all(_identifier(claims[name]) for name in ("sub", "client_id", "jti")) or
                    claims["sub"] not in self.allowed_subjects or claims["client_id"] not in self.allowed_clients or
                    type(claims["iat"]) is not int or type(claims["exp"]) is not int or
                    not 0 < claims["exp"] - claims["iat"] <= MAX_LIFETIME_SECONDS or
                    ("nbf" in claims and (type(claims["nbf"]) is not int or claims["nbf"] >= claims["exp"]))):
                return None
            scope = claims["scope"]
            if not isinstance(scope, str) or len(scope) > 1024:
                return None
            scopes = scope.split(" ")
            if not all(_SCOPE.fullmatch(value) for value in scopes) or REQUIRED_SCOPE not in scopes:
                return None
            return Principal(claims["sub"], claims["client_id"], claims["exp"])
        except (jwt.PyJWTError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            return None
