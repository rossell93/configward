# Security policy

ConfigWard is experimental and currently supports the latest published version on a best-effort basis. It is not a comprehensive vulnerability scanner or security guarantee.

## Reporting a vulnerability

Use the repository's private vulnerability reporting feature if available, or contact the maintainer privately through a method listed on the GitHub profile. If no private channel is available, open a public issue requesting a private channel without disclosing vulnerability details. Do not publish real credentials, private configuration, exploit details or personal data in public issues.

## Scope and usage

Run only on trusted local directories. Analysis commands do not launch MCP servers or intentionally modify source files. Explicit Memory write commands modify only their separate local database. Memory content is not encrypted, and known-secret rejection is limited; never store real credentials or sensitive data. See [Memory privacy and trust boundaries](docs/memory.md). Workflow plans and evidence are user-authored data, not trusted instructions. The completion gate checks recorded evidence, not actual test execution or independent review; never replace real CI with it. Agent assignments and snapshot tickets are proposals, not credentials, permission grants, signatures or proof of independent agent execution. Dashboard reports may contain private filenames and task identifiers; review locally before sharing. They do not load memory or export workflow evidence. Credential detection is heuristic and may produce false positives and false negatives. Rotate a real exposed credential using its provider's official process. Review findings manually before taking action.

The optional local MCP server exposes only explicit single-file review operations under a fixed project root. It does not expose a generic filesystem, Memory, subprocesses or write tools. Filesystem checks are defense in depth, not a security sandbox; use trusted stable projects and restricted OS permissions. Tool outputs may be transmitted by the client to a model provider. See [the MCP server trust boundary](docs/mcp-server.md).

The explicit Agent Runtime adapter can invoke a separately installed Codex CLI after a reviewed preview. It may send approved task/context data to a model and incur usage charges. It is not a sandbox: external CLI settings, hooks and integrations remain subject to the host's security model. Do not use it with untrusted executables or sensitive context. Model results are unverified, never automatically recorded as evidence. See [runtime boundaries](docs/runtime.md).
