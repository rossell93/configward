"""Stateless MCP HTTP pilot: fixed synthetic examples only, no project access."""

from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Any, Literal
import os
import re

import configward as core
import configward_mcp as local


MAX_REQUEST_BYTES = 16_384
SAMPLES = MappingProxyType({
    "clean-json": (".mcp.json", '{"mcpServers":{"demo":{"command":"demo"}}}'),
    "broken-json": (".mcp.json", '{"mcpServers":{"demo":{"command":"demo",},},}'),
    "risk-json": (".mcp.json", '{"mcpServers":{"demo":{"url":"http://example.invalid/mcp"}}}'),
    "codex-toml": (".codex/config.toml", '[mcp_servers.demo]\ncommand = "demo"\n'),
    "vscode-jsonc": (".vscode/mcp.json", '{// example\n"servers":{"demo":{"command":"demo"},},}'),
    "repeated-instructions": ("AGENTS.md", "Inspect the final exported result and verify every required property before reporting completion of the selected synthetic task.\n\nInspect the final exported result and verify every required property before reporting completion of the selected synthetic task.\n"),
})
SampleName = Literal["clean-json", "broken-json", "risk-json", "codex-toml", "vscode-jsonc", "repeated-instructions"]
TOOL_NAMES = ("configward_scan_sample", "configward_doctor_sample", "configward_risk_sample", "configward_context_sample", "configward_explain_rule")
NOTICE = "Synthetic-example pilot only. No user files, secrets, URLs or commands are accepted or accessed."


class SampleScope:
    """The selected virtual file lives only in this request, not on disk."""

    def __init__(self, sample):
        if not isinstance(sample, str) or sample not in SAMPLES:
            raise local.ScopeError("Select one of the listed synthetic examples.")
        self._path, self._content = SAMPLES[sample]

    def read(self, path):
        if path != self._path:
            raise local.ScopeError("Only the selected synthetic example is available.")
        relative = PurePosixPath(self._path)
        return relative, core._configuration_kind(relative), self._content, len(self._content.encode("utf-8"))


def inspect_sample(sample, operation):
    scope = SampleScope(sample)
    path, _ = SAMPLES[sample]
    if operation == "scan":
        report = local.scan(scope, path)
    elif operation == "doctor":
        report = local.scan(scope, path, explain=True)
    elif operation == "risk":
        report = local.review_risk(scope, path)
    elif operation == "context":
        report = local.review_context(scope, path)
    else:
        raise local.ScopeError("Unsupported example operation.")
    return {**report, "sample": sample, "input_scope": "synthetic-only", "pilot_notice": NOTICE}


def explain_sample_rule(code):
    if not isinstance(code, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", code):
        raise local.ScopeError("Select a known diagnostic or risk code.")
    return {**local.explain_rule(code), "input_scope": "synthetic-only", "pilot_notice": NOTICE}


def create_server():
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations

    server = MCPServer("ConfigWard MCP Pilot", version=core.__version__, instructions=NOTICE)
    hints = ToolAnnotations(read_only_hint=True, open_world_hint=False)

    def guarded(function, *args):
        try:
            return function(*args)
        except local.ScopeError as exc:
            raise ToolError(str(exc)) from None

    @server.tool(annotations=hints)
    def configward_scan_sample(sample: SampleName) -> dict[str, Any]:
        """Run the actual ConfigWard syntax/shape scanner on a fixed synthetic example."""
        return guarded(inspect_sample, sample, "scan")

    @server.tool(annotations=hints)
    def configward_doctor_sample(sample: SampleName) -> dict[str, Any]:
        """Explain findings and preview comma removal in a fixed example. No file writes."""
        return guarded(inspect_sample, sample, "doctor")

    @server.tool(annotations=hints)
    def configward_risk_sample(sample: SampleName) -> dict[str, Any]:
        """Review static risk indicators in a fixed example. No connections or commands."""
        return guarded(inspect_sample, sample, "risk")

    @server.tool(annotations=hints)
    def configward_context_sample(sample: Literal["repeated-instructions"]) -> dict[str, Any]:
        """Count exact repeated paragraphs in a fixed synthetic instruction example."""
        return guarded(inspect_sample, sample, "context")

    @server.tool(annotations=hints)
    def configward_explain_rule(code: str) -> dict[str, Any]:
        """Return static guidance for a known ConfigWard diagnostic/risk code."""
        return guarded(explain_sample_rule, code)

    return server


def create_app(hosts=("127.0.0.1", "localhost"), *, origins=()):
    """Create the official SDK ASGI app. Host allowlist is supplied by the operator."""
    from mcp.server.transport_security import TransportSecuritySettings
    from starlette.responses import JSONResponse

    hosts = tuple(dict.fromkeys(hosts))
    if not hosts or any(not isinstance(host, str) or not re.fullmatch(r"[a-zA-Z0-9.-]+", host) for host in hosts):
        raise ValueError("An explicit hostname allowlist is required.")
    server = create_server()

    @server.custom_route("/health", methods=["GET"])
    async def health(_request):
        return JSONResponse({"status": "ok", "engine_version": core.__version__,
                             "scope": "synthetic-only", "tool_count": len(TOOL_NAMES)})

    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[item for host in hosts for item in (host, host + ":*")],
        allowed_origins=list(origins),
    )
    return server.streamable_http_app(streamable_http_path="/mcp", stateless_http=True,
                                     json_response=True, max_request_body_size=MAX_REQUEST_BYTES,
                                     transport_security=security)


def hosted_app():
    """Use only explicitly configured or provider-assigned hostnames, not request headers."""
    hosts = [host.strip() for host in os.environ.get("CONFIGWARD_MCP_ALLOWED_HOSTS", "").split(",") if host.strip()]
    for key in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
        value = os.environ.get(key)
        if value:
            hosts.append(value)
    if not hosts:
        raise ValueError("Set CONFIGWARD_MCP_ALLOWED_HOSTS before hosting this pilot.")
    return create_app(hosts)
