"""Offline discovery preflight for a predefined public OAuth client, not a login test."""

import argparse
import json
import sys

from scripts.mcp_secure_auth import REQUIRED_SCOPE, _https_url


MAX_METADATA_BYTES = 65_536
NOTICE = ("Metadata-only review for the predefined public-client profile. "
          "No URLs fetched, tokens issued or account access verified. "
          "A passing report is not authorization to deploy or process private data.")


def _strings(value):
    return (isinstance(value, list) and 0 < len(value) <= 256 and
            all(isinstance(item, str) and 0 < len(item) <= 1024 for item in value))


def _includes(metadata, name, value):
    items = metadata.get(name)
    return _strings(items) and value in items


def check_metadata(issuer, resource, authorization_metadata, resource_metadata):
    """Check selected public metadata against an explicit ConfigWard profile."""
    if (not _https_url(issuer) or not _https_url(resource, resource=True) or
            not isinstance(authorization_metadata, dict) or not isinstance(resource_metadata, dict)):
        raise ValueError("Invalid metadata input or expected identity.")
    authorization, protected = authorization_metadata, resource_metadata
    errors, warnings = [], []
    if authorization.get("issuer") != issuer:
        errors.append("ISSUER_MISMATCH")
    if protected.get("resource") != resource:
        errors.append("RESOURCE_MISMATCH")
    if protected.get("authorization_servers") != [issuer]:
        errors.append("AUTHORIZATION_SERVERS_MISMATCH")
    for key, code in (("authorization_endpoint", "AUTHORIZATION_ENDPOINT_INVALID"),
                      ("token_endpoint", "TOKEN_ENDPOINT_INVALID"), ("jwks_uri", "JWKS_URI_INVALID")):
        if not _https_url(authorization.get(key)):
            errors.append(code)
    if not _includes(authorization, "code_challenge_methods_supported", "S256"):
        errors.append("PKCE_S256_REQUIRED")
    if not _includes(authorization, "response_types_supported", "code"):
        errors.append("CODE_RESPONSE_REQUIRED")
    # The standards define an authorization-code default if grant types are absent.
    if "grant_types_supported" in authorization and not _includes(authorization, "grant_types_supported", "authorization_code"):
        errors.append("AUTHORIZATION_CODE_REQUIRED")
    if not _includes(authorization, "token_endpoint_auth_methods_supported", "none"):
        errors.append("PUBLIC_CLIENT_METHOD_REQUIRED")
    if not _includes(protected, "scopes_supported", REQUIRED_SCOPE):
        errors.append("RESOURCE_REVIEW_SCOPE_REQUIRED")
    if "bearer_methods_supported" in protected and not _includes(protected, "bearer_methods_supported", "header"):
        errors.append("BEARER_HEADER_REQUIRED")
    # Some providers publish OIDC scopes rather than all custom API scopes.
    # This still requires an observed authorization and token exchange.
    if not _includes(authorization, "scopes_supported", REQUIRED_SCOPE):
        warnings.append("PROVIDER_REVIEW_SCOPE_UNCONFIRMED")
    identification = authorization.get("authorization_response_iss_parameter_supported", False)
    if type(identification) is not bool:
        errors.append("ISSUER_IDENTIFICATION_INVALID")
        callback = "unconfirmed"
    else:
        callback = "stable-issuer-identification" if identification else "connection-specific"
    return {"input_scope": "public-metadata-only", "profile": "predefined-public-client",
            "metadata_passed": not errors, "errors": errors, "warnings": warnings,
            "callback_mode": callback, "ready_for_private_data": False, "notice": NOTICE}


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate metadata key.")
        result[key] = value
    return result


def _invalid_constant(_value):
    raise ValueError("Invalid JSON constant.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        data = sys.stdin.buffer.read(MAX_METADATA_BYTES + 1)
        if len(data) > MAX_METADATA_BYTES:
            raise ValueError("Oversized metadata input.")
        document = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_pairs,
                              parse_constant=_invalid_constant)
        if not isinstance(document, dict) or set(document) != {
                "issuer", "resource", "authorization_metadata", "resource_metadata"}:
            raise ValueError("Unexpected metadata input fields.")
        result = check_metadata(**document)
    except (OSError, UnicodeError, ValueError, RecursionError):
        print("ConfigWard OAuth preflight: Invalid or oversized metadata input.", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
    return 0 if result["metadata_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
