# ConfigWard 0.4.0 tool reference

The experimental 0.4.0 Python distribution is published.
Install from a reviewed checkout with `python -m pip install ".[skills]"`.
The optional extra enables advanced YAML parsing; the core tools need only
the Python standard library. The published 0.3.0 package predates the
unified launcher.

| Tool | Standalone command | Purpose |
| --- | --- | --- |
| scan | configward | Supported file syntax and shape checks |
| doctor | configward-doctor | Guidance and review-only repair coordinates |
| convert | configward-convert | Conservative Claude Code/Codex MCP conversion |
| compare (source preview) | configward-compare | Read-only literal MCP comparison for Claude, Codex and VS Code |
| migrate (source preview) | configward-migrate | Approved verified portable Claude-to-Codex copy |
| risk | configward-risk | Heuristic static risk review |
| skills | configward-skills | Optional bounded YAML and reference validation |
| optimize | configward-optimize | Context inventory and exact duplicate review |
| memory | configward-memory | Explicit per-project local SQLite notebook |
| workflow | configward-workflow | Dependency-aware plans and evidence recording |
| agents | configward-agents | Proposed role assignments and result intake |
| orchestrate (source preview) | configward-orchestrate | All-or-nothing advisory routing, context and Runtime approval |
| assist (source preview) | configward-assist | Explicit goal-based local checks and supervised previews |
| dashboard | configward-dashboard | Static local HTML and JSON reports |
| benchmark | configward-benchmark | Labeled synthetic evaluation |

`configward --tools` lists the available modules.
Use `configward --tool NAME --help` for the module's actual options.
Arguments after NAME are forwarded unchanged and the module's exit
code is preserved. The dispatcher imports only a fixed known module;
it does not dynamically execute configured commands or arbitrary code.
Existing command names and scanner paths remain supported.

## What this release does not do

No model or external agent is launched by the planner. Workflow evidence
is user-attested, not proof of actual successful tests. The converter
does not silently migrate unsupported authentication or permissions.
Memory writes require explicit commands and the database is not encrypted.
Dashboard is a static report; review its filenames before sharing.
Optimize uses a rough byte-based token proxy, not measured billing data.
Benchmark's 52 cases are internal regression examples, not proof of
superiority over other projects.

See the individual module guides in this directory for limits and privacy.
