# Secure Engine: pinned public signing keys

The offline key loader connects an explicitly approved public JSON Web Key
Set (JWKS) snapshot to the existing strict single-key `TokenPolicy`. It does
not fetch discovery metadata or JWKS, issue tokens, start a listener, or change
the anonymous pilot or any deployed application.

## Trust boundary

First verify the provider's actual public discovery documents and the intended
issuer/resource with [OAuth preflight](mcp-oauth-preflight.md). Retrieve the
public JWKS through a separately reviewed HTTPS workflow and approve the
expected key ID and RFC 7638 SHA-256 JWK thumbprint out of band. Do not treat
an unverified snapshot's own thumbprint, an incoming token header, or a
matching `kid` alone as proof of trust.

The loader accepts up to 65,536 bytes of UTF-8 JSON with a single `keys` list
of 1–32 entries. Duplicate JSON members, duplicate or absent key IDs and
private or symmetric key material are refused. The selected key must be RSA,
2048–4096 bits, with exponent 65537, canonical unpadded base64url integers and
signing/verification metadata compatible with RS256. The SHA-256 thumbprint
binds the canonical public `e`, `kty` and `n` members; certificate chains and
certificate thumbprints are not used as trust anchors. Remote key URL fields
on the selected key are refused. No network or filesystem lookup occurs.

Use the reviewed checkout with the crypto dependencies from the existing
[access-token policy](mcp-secure-auth.md). The Python API is:

~~~python
from scripts.mcp_secure_jwks import policy_from_jwks

# Values must be supplied by an authorized operator from verified sources.
policy = policy_from_jwks(
    public_jwks_bytes,
    issuer=approved_issuer,
    resource=approved_resource,
    key_id=approved_key_id,
    thumbprint=approved_rfc7638_sha256_thumbprint,
    allowed_subjects=frozenset(approved_subject_ids),
    allowed_clients=frozenset(approved_client_ids),
)
~~~

The same `TokenPolicy` still enforces the exact issuer, resource, identity,
client, scope and token lifetime. Invalid key input raises a static error.
There is no permissive fallback or automatic key refresh. For rotation,
review the new snapshot and its new pin, then explicitly construct a new
policy. Old policy instances remain valid under their original configuration
until replaced; this is not live revocation or overlapping-key rotation.
Real provider compatibility, key lifecycle and revocation, OAuth exchange,
resource budgets and logging/privacy review remain required before hosting.

The [authenticated synthetic pilot](mcp-oauth-pilot.md) uses this key loader
with an explicit operator configuration for the first real OAuth connection
test. It does not expose arbitrary content.

## Verify

~~~sh
python -m unittest tests.test_mcp_secure_jwks -v
~~~

Tests use ephemeral RSA keys, including rejected weak keys, altered snapshots,
malformed inputs and explicit rotation with signed synthetic tokens. No
provider accounts, actual credentials, private content or model calls are used.
