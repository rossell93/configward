"""Synthetic signed-token contract tests; no server or identity provider."""
import importlib.util
import time
import unittest
from unittest.mock import patch

from scripts import mcp_secure_auth as auth


@unittest.skipUnless(importlib.util.find_spec("jwt") and importlib.util.find_spec("cryptography"),
                     "Optional secure-auth dependencies not installed")
class SecureAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        cls.jwt = jwt
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.issuer = "https://identity.example.invalid/"
        self.resource = "https://review.example.invalid/mcp"
        self.now = int(time.time())
        self.policy = auth.TokenPolicy(self.issuer, self.resource, "key-1", self.key.public_key(),
                                       frozenset({"owner"}), frozenset({"review-client"}))
        self.claims = {"iss": self.issuer, "aud": self.resource, "sub": "owner",
                       "client_id": "review-client", "scope": "configward:review",
                       "iat": self.now - 10, "exp": self.now + 300, "jti": "test-unique-id"}

    def sign(self, changes=None, *, remove=(), key=None, headers=None, algorithm="RS256"):
        claims = {**self.claims, **(changes or {})}
        for name in remove:
            claims.pop(name, None)
        return self.jwt.encode(claims, self.key if key is None else key, algorithm=algorithm,
                               headers={"typ": "at+jwt", "kid": "key-1", **(headers or {})})

    def test_valid_signed_access_token(self):
        token = self.sign()
        principal = self.policy.verify(token)
        self.assertEqual(principal.subject, "owner")
        self.assertEqual(principal.client_id, "review-client")
        self.assertEqual(principal.expires_at, self.claims["exp"])
        self.assertNotIn(token, repr(principal))

    def test_invalid_signature_key_and_type(self):
        for token in (self.sign(key=self.other_key), self.sign(headers={"kid": "other"}),
                      self.sign(headers={"typ": "JWT"}), self.sign(headers={"jku": "https://evil.invalid"}),
                      self.sign(key="unrelated-synthetic-key-" * 3, algorithm="HS256")):
            with self.subTest(case=token.split(".")[0]):
                self.assertIsNone(self.policy.verify(token))

    def test_wrong_issuer_audience_subject_client_or_scope(self):
        for changes in ({"iss": "https://other.invalid"}, {"aud": "https://other.invalid/mcp"},
                        {"aud": [self.resource, "https://other.invalid/mcp"]}, {"sub": "stranger"},
                        {"client_id": "another-client"}, {"scope": "configward:write"},
                        {"scope": "prefix-configward:review"}, {"scope": ["configward:review"]}):
            with self.subTest(changes=changes):
                self.assertIsNone(self.policy.verify(self.sign(changes)))

    def test_time_claims_and_required_claims(self):
        for changes in ({"exp": self.now - 1}, {"iat": self.now + 200},
                        {"nbf": self.now + 200}, {"exp": self.now + 3600},
                        {"iat": str(self.now - 10)}, {"exp": float(self.now + 300)},
                        {"exp": True}, {"jti": ""}):
            with self.subTest(changes=changes):
                self.assertIsNone(self.policy.verify(self.sign(changes)))
        for claim in self.claims:
            with self.subTest(missing=claim):
                self.assertIsNone(self.policy.verify(self.sign(remove=(claim,))))

    def test_malformed_and_oversized_tokens(self):
        for token in (None, b"a.b.c", "", "a.b.c", "é.a.b", "x" * (auth.MAX_TOKEN_CHARS + 1),
                      self.sign() + "\n"):
            with self.subTest(kind=type(token).__name__):
                self.assertIsNone(self.policy.verify(token))

    def test_policy_requires_https_public_key_and_explicit_allowlists(self):
        args = [self.issuer, self.resource, "key-1", self.key.public_key(),
                frozenset({"owner"}), frozenset({"review-client"})]
        for index, value in ((0, "http://identity.invalid"), (0, "https://user@identity.invalid"),
                             (1, "https://review.invalid/mcp?token=bad"), (1, "https://review.invalid/other"),
                             (2, ""), (3, self.key), (4, frozenset()), (5, frozenset()), (4, "owner")):
            modified = args[:]
            modified[index] = value
            with self.subTest(index=index), self.assertRaises(ValueError):
                auth.TokenPolicy(*modified)

    def test_verifier_has_no_network_or_filesystem_side_effect(self):
        token = self.sign()
        deny = AssertionError("Unexpected external effect")
        with patch("socket.getaddrinfo", side_effect=deny), patch("socket.socket.connect", side_effect=deny), \
             patch("builtins.open", side_effect=deny), patch("os.open", side_effect=deny), \
             patch("subprocess.Popen", side_effect=deny):
            self.assertIsNotNone(self.policy.verify(token))
            self.assertIsNone(self.policy.verify("a.b.c"))
