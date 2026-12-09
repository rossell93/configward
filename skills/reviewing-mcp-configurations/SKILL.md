---
name: reviewing-mcp-configurations
description: Use when someone needs to audit MCP configuration JSON or TOML, compare Claude Code and Codex servers, investigate configuration drift or incomplete coverage, or prepare a reviewed MCP migration.
license: MIT
metadata:
  author: RossellForge
  version: "0.1.0"
---

# Reviewing MCP configurations

**Purpose.** An optional specialist for MCP configuration review, distinct from runtime checks. Use the general `configward` Skill for broad planning. Not for general coding, writing, design, or project continuity. This prototype is not installed automatically.

## Review one explicit scope

1. Identify the selected client, file and requested outcome. Is the task a syntax check, static risk review, literal comparison, or migration preview? When the client schema or desired reference is missing, label coverage **incomplete** instead of assuming equivalence.
2. Discover the tools actually available in this host. Prefer a reviewed local read-only ConfigWard CLI for an explicitly authorized real project. Verify its version and command help; development builds may differ. Otherwise use supported host inspectors for a bounded, local analysis.
3. Restrict remote ConfigWard MCP pilots to their repository-authored **synthetic** samples. Never send **private** configurations, credentials or customer files to a synthetic-only endpoint. Never execute commands or contact endpoints declared by MCP configuration files during a static review.
4. Check the right contract: strict JSON/TOML syntax, recognized MCP maps and transports, literal differences between selected reference and target, and unsupported authentication, headers, permissions, placeholders and client-only fields. A well-formed file can still have wrong server commands or URLs.
5. Keep analysis separate from changes: diagnosis and comparison are **read-only**. If asked to migrate, produce a preview first; a **reviewed copy** requires the user's explicit **authorization**, and verification must show that originals remain unchanged. Never silently overwrite source or target settings.

## Report the result

State the exact files and scope checked; tools that actually ran; syntax and risk findings; any confirmed drift; unassessed fields; and the observed exit code or host evidence. In Compare's supported literal subset, exit 0 means match, 1 means drift, and 2 means invalid or incomplete—not clean. Report unknown security and effective client behavior as unknown. Do not equate synthetic tool parity or a successful preview with independent validation or production readiness.

| Request | Correct route |
| --- | --- |
| “Is this JSON syntactically valid?” | Bounded local parse and shape check, not a connectivity test. |
| “Does Codex match Claude?” | Select explicit reference and target; report differences and completeness. |
| “Move these servers” | Preview supported portable subset; obtain approval for a separate, verified copy. |
| “Audit this private file with hosted MCP” | Refuse that remote transfer; propose a reviewed local-only route. |
