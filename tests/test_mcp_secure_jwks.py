"""Offline pinned public-key selection and signed-token integration tests."""
import base64
import hashlib
import importlib.util
import json
import time
import unittest
from unittest.mock import patch

from scripts import mcp_secure_jwks as jwks


CRYPTO = bool(importlib.util.find_spec("jwt") and importlib.util.find_spec("cryptography"))


def encoded_integer(value):
    data = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def key_document(key, kid):
    numbers = key.public_key().public_numbers()
    return {"kty": "RSA", "kid": kid, "alg": "RS256", "use": "sig",
            "n": encoded_integer(numbers.n), "e": encoded_integer(numbers.e)}


def fingerprint(key):
    canonical = json.dumps({name: key[name] for name in ("e", "kty", "n")},
                           sort_keys=True, separators=(",", ":")).encode("ascii")
    return base64.urlsafe_b64encode(hashlib.sha256(canonical).digest()).decode("ascii").rstrip("=")


@unittest.skipUnless(CRYPTO, "Optional crypto dependencies not installed")
class PinnedKeysTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        cls.jwt = jwt
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.next_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.weak_key = rsa.generate_private_key(public_exponent=65537, key_size=1024)

    def setUp(self):
        self.first = key_document(self.key, "first")
        self.second = key_document(self.next_key, "second")
        self.pin = fingerprint(self.first)

    def document(self, *keys):
        return json.dumps({"keys": list(keys)}).encode("utf-8")

    def load(self, data=None, *, kid="first", pin=None):
        return jwks.select_public_key(self.document(self.first, self.second) if data is None else data,
                                      key_id=kid, thumbprint=self.pin if pin is None else pin)

    def policy(self, kid, key):
        return jwks.policy_from_jwks(self.document(self.first, self.second),
                                     issuer="https://identity.example.invalid/",
                                     resource="https://review.example.invalid/mcp",
                                     key_id=kid, thumbprint=fingerprint(key),
                                     allowed_subjects=frozenset({"owner"}),
                                     allowed_clients=frozenset({"client"}))

    def sign(self, key, kid):
        now = int(time.time())
        return self.jwt.encode({"iss": "https://identity.example.invalid/", "aud": "https://review.example.invalid/mcp",
                                "sub": "owner", "client_id": "client", "scope": "configward:review",
                                "iat": now - 1, "exp": now + 300, "jti": "synthetic-id"},
                               key, algorithm="RS256", headers={"typ": "at+jwt", "kid": kid})

    def test_selects_exact_pinned_rsa_key(self):
        key = self.load()
        self.assertEqual(key.public_numbers(), self.key.public_key().public_numbers())
        self.assertEqual(self.load(kid="second", pin=fingerprint(self.second)).public_numbers(),
                         self.next_key.public_key().public_numbers())

    def test_missing_duplicate_or_substituted_key_refused(self):
        for data, kid in ((self.document(self.second), "first"),
                          (self.document(self.first, self.first), "first"),
                          (self.document({**self.second, "kid": "first"}), "first")):
            with self.subTest(kid=kid), self.assertRaises(ValueError):
                self.load(data, kid=kid)
        with self.assertRaises(ValueError):
            self.load(pin=fingerprint(self.second))

    def test_rejects_private_material_anywhere(self):
        for field in ("d", "p", "q", "dp", "dq", "qi", "oth", "k"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.load(self.document(self.first, {**self.second, field: "not-public"}))

    def test_selected_key_metadata_and_strength(self):
        for changes in ({"kty": "EC"}, {"alg": "HS256"}, {"use": "enc"},
                        {"key_ops": ["sign"]}, {"key_ops": ["verify", "sign"]},
                        {"x5u": "https://untrusted.invalid/key"}, {"jku": "https://untrusted.invalid/jwks"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.load(self.document({**self.first, **changes}))
        weak = key_document(self.weak_key, "first")
        with self.assertRaises(ValueError):
            self.load(self.document(weak), pin=fingerprint(weak))
        permitted = {**self.first, "key_ops": ["verify"], "x5c": ["ignored-certificate"]}
        self.assertEqual(self.load(self.document(permitted)).key_size, 2048)

    def test_noncanonical_rsa_parameters_and_pin(self):
        for changes in ({"n": "A" + self.first["n"]}, {"n": self.first["n"] + "="},
                        {"n": "x" * 800}, {"e": "Ag"}, {"e": "AAEAAQ"}, {"e": "A"}, {"e": 65537}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.load(self.document({**self.first, **changes}))
        for pin in ("", self.pin + "=", "!" * 43, "A" * 42 + "B"):
            with self.subTest(pin=pin), self.assertRaises(ValueError):
                self.load(pin=pin)

    def test_bounded_strict_json(self):
        for data in (b'{"keys":[],"keys":[]}', b'{"keys":[{"kid":"a","kid":"b"}]}',
                     b'{"keys":[NaN]}', b"\xff", b"{}", b'{"keys":[]}',
                     b'{"keys":{},"extra":1}', b" " * (jwks.MAX_JWKS_BYTES + 1),
                     self.document(*[{**self.first, "kid": str(i)} for i in range(jwks.MAX_KEYS + 1)]),
                     self.document(self.first, {"kty": "RSA"}), "not-bytes"):
            with self.subTest(kind=type(data).__name__), self.assertRaises(ValueError):
                self.load(data)

    def test_rotation_requires_new_approved_policy(self):
        first = self.policy("first", self.first)
        second = self.policy("second", self.second)
        original = self.sign(self.key, "first")
        rotated = self.sign(self.next_key, "second")
        self.assertEqual(first.verify(original).subject, "owner")
        self.assertIsNone(first.verify(rotated))
        self.assertIsNone(first.verify(self.sign(self.next_key, "first")))
        self.assertEqual(second.verify(rotated).subject, "owner")
        self.assertIsNone(second.verify(original))

    def test_no_external_effects_or_input_echo(self):
        deny = AssertionError("Unexpected external effect")
        with patch("socket.getaddrinfo", side_effect=deny), patch("socket.socket.connect", side_effect=deny), \
             patch("builtins.open", side_effect=deny), patch("os.open", side_effect=deny), \
             patch("subprocess.Popen", side_effect=deny):
            self.assertEqual(self.load().key_size, 2048)
            with self.assertRaises(ValueError) as failure:
                self.load(kid="private-selector")
            self.assertNotIn("private-selector", str(failure.exception))
